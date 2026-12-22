"""Verified-email sign-in, with an ownership-checked migration of existing data."""
from datetime import datetime, timezone
from hashlib import sha256
import re
import secrets
import time
from bson import ObjectId
from flask import current_app, flash, redirect, render_template, request, session, url_for
from pymongo.errors import DuplicateKeyError
from models.user_model import check_password
from utils.db import get_db
from utils import firebase_auth as firebase


def csrf_token():
    if "auth_csrf" not in session:
        session["auth_csrf"] = secrets.token_urlsafe(32)
    return session["auth_csrf"]


def csrf_valid():
    expected = session.get("auth_csrf", "")
    supplied = request.form.get("auth_csrf", "")
    return bool(expected and supplied and supplied.isascii() and secrets.compare_digest(expected, supplied))


def limited(identifier):
    # Atomic per-address limit shared across workers; no address stored in this collection.
    db = get_db()
    if not current_app.extensions.get("auth_limit_index"):
        db.auth_limits.create_index("expires_at", expireAfterSeconds=0)
        current_app.extensions["auth_limit_index"] = True
    window = int(time.time()) // 600
    digest = sha256(identifier.strip().lower().encode()).hexdigest()
    key = f"{window}:{digest}"
    try:
        db.auth_limits.update_one({"_id": key}, {"$inc": {"count": 1}, "$setOnInsert": {
            "expires_at": datetime.fromtimestamp((window + 2) * 600, timezone.utc)}}, upsert=True)
    except DuplicateKeyError:
        db.auth_limits.update_one({"_id": key}, {"$inc": {"count": 1}})
    return db.auth_limits.find_one({"_id": key})["count"] > 10


def find_user(identifier):
    field = "email" if "@" in identifier else "username"
    matches = list(get_db().users.find({field: {"$regex": "^" + re.escape(identifier) + "$", "$options": "i"}}).limit(2))
    if len(matches) > 1:
        raise firebase.AuthError("ACCOUNT_CONFLICT")
    return matches[0] if matches else None


def _message(error):
    if error.code == "UNAVAILABLE":
        return "Sign-in is temporarily unavailable. Please try again shortly."
    if error.code in {"TOO_MANY_ATTEMPTS_TRY_LATER", "QUOTA_EXCEEDED"}:
        return "Too many attempts. Please wait a few minutes before trying again."
    if error.code == "ACCOUNT_CONFLICT":
        return "This account needs help reconnecting. Please contact HabitOS support."
    return "Unable to sign in. Check your details, or use Forgot password."


def _send(token, email):
    try:
        firebase.send_verification(token)
    except firebase.AuthError:
        flash("Your account is saved, but we couldn't send the verification email. Sign in and choose Resend to try again.", "warning")
        return
    flash("Verification email sent. Open the link in your inbox (check Spam too), then sign in here.", "success")


def _link(user):
    """Only called with a server-confirmed, verified Firebase account."""
    db = get_db()
    uid, email = user["localId"], user["email"].strip().lower()
    existing = find_user(email)
    linked_user = db.users.find_one({"firebase_uid": uid}, {"_id": 1})
    if linked_user and (not existing or linked_user["_id"] != existing["_id"]):
        raise firebase.AuthError("ACCOUNT_CONFLICT")
    if existing:
        linked = existing.get("firebase_uid")
        if linked and linked != uid:
            raise firebase.AuthError("ACCOUNT_CONFLICT")
        result = db.users.update_one({"_id": existing["_id"], "$or": [
            {"firebase_uid": {"$exists": False}}, {"firebase_uid": uid}]},
            {"$set": {"firebase_uid": uid, "email_verified": True}, "$unset": {"password": ""}})
        if not result.matched_count:
            raise firebase.AuthError("ACCOUNT_CONFLICT")
        return existing
    username = str(user.get("displayName") or email.split("@", 1)[0]).strip()[:30] or "HabitOS user"
    if find_user(username):
        username = username[:20] + "-" + sha256(uid.encode()).hexdigest()[:8]
    # Stable document id makes simultaneous first logins create a single account.
    document_id = ObjectId(sha256((current_app.config["FIREBASE_PROJECT_ID"] + ":" + uid).encode()).hexdigest()[:24])
    db.users.update_one({"_id": document_id}, {"$setOnInsert": {
        "username": username, "email": email, "email_verified": True, "firebase_uid": uid,
        "avatar": "", "bio": "", "created_at": datetime.now(timezone.utc),
        "settings": {"theme": "dark", "notifications": True},
    }}, upsert=True)
    return db.users.find_one({"_id": document_id})


def _start_session(remote):
    local = _link(remote)
    session.clear()
    session.permanent = True
    session.update(user_id=str(local["_id"]), username=local["username"], auth_provider="firebase")
    return url_for("dashboard.index")


def google_login():
    if not csrf_valid():
        return {"error": "Your sign-in page expired. Refresh it and try again."}, 400
    try:
        if limited("google:" + session["auth_csrf"]):
            raise firebase.AuthError("TOO_MANY_ATTEMPTS_TRY_LATER")
        remote = firebase.google_account(request.form.get("id_token", ""))
        return {"redirect": _start_session(remote)}
    except firebase.AuthError as error:
        if error.code == "INVALID_ID_TOKEN":
            return {"error": "Please choose a verified Google account and try again."}, 401
        return {"error": _message(error)}, 503 if error.code == "UNAVAILABLE" else 400


def login():
    if request.method == "GET":
        return render_template("login.html")
    if not csrf_valid():
        flash("Your form expired. Please try again.", "warning")
        return render_template("login.html"), 400
    identifier = request.form.get("identifier", "").strip()[:254]
    password = request.form.get("password", "")
    if not identifier or not password or len(password) > 4096:
        flash("Enter your email or username and password.", "danger")
        return render_template("login.html"), 400
    try:
        local = find_user(identifier)
        email = local["email"] if local else identifier.lower()
        if "@" not in email:
            raise firebase.AuthError("INVALID_LOGIN_CREDENTIALS")
        if limited(email):
            raise firebase.AuthError("TOO_MANY_ATTEMPTS_TRY_LATER")
        try:
            result = firebase.sign_in(email, password)
        except firebase.AuthError as error:
            if (error.code not in {"EMAIL_NOT_FOUND", "INVALID_LOGIN_CREDENTIALS"} or not local
                    or local.get("firebase_uid") or not local.get("password")
                    or not check_password(local["password"], password)):
                raise
            # First sign-in for a legacy account: require both old password and email verification.
            result = firebase.sign_up(email, password, local["username"])
            _send(result["idToken"], email)
            return render_template("login.html", unverified_email=email)
        remote = firebase.account(result["idToken"])
        if remote.get("emailVerified") is not True:
            if request.form.get("action") == "resend":
                _send(result["idToken"], email)
            else:
                flash("Verify your email first. Check your inbox and Spam, or enter your password and choose Resend below.", "warning")
            return render_template("login.html", unverified_email=email)
        return redirect(_start_session(remote))
    except firebase.AuthError as error:
        flash(_message(error), "danger")
        return render_template("login.html"), 503 if error.code == "UNAVAILABLE" else 400


def register():
    if request.method == "GET":
        return render_template("register.html")
    if not csrf_valid():
        flash("Your form expired. Please try again.", "warning")
        return render_template("register.html"), 400
    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if (not 1 <= len(username) <= 30 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
            or len(email) > 254 or not 6 <= len(password) <= 4096
            or password != request.form.get("confirm_password", "")):
        flash("Enter a username (up to 30 characters), valid email, and matching passwords of at least 6 characters.", "danger")
        return render_template("register.html"), 400
    try:
        if limited(email):
            raise firebase.AuthError("TOO_MANY_ATTEMPTS_TRY_LATER")
        if find_user(username) and not find_user(email):
            flash("Username already taken. Choose another.", "danger")
            return render_template("register.html"), 400
        try:
            result = firebase.sign_up(email, password, username)
        except firebase.AuthError as error:
            if error.code != "EMAIL_EXISTS":
                raise
            # Recover from a previous email delivery failure, without changing anyone's password.
            result = firebase.sign_in(email, password)
        _send(result["idToken"], email)
        return redirect(url_for("auth.login"))
    except firebase.AuthError as error:
        flash(_message(error), "danger")
        return render_template("register.html"), 503 if error.code == "UNAVAILABLE" else 400


def forgot_password():
    if request.method == "POST":
        if not csrf_valid():
            flash("Your form expired. Please try again.", "warning")
            return render_template("forgot_password.html"), 400
        email = request.form.get("email", "").strip().lower()[:254]
        try:
            if limited(email):
                raise firebase.AuthError("TOO_MANY_ATTEMPTS_TRY_LATER")
            firebase.reset_password(email)
        except firebase.AuthError as error:
            if error.code not in {"EMAIL_NOT_FOUND", "INVALID_EMAIL"}:
                flash(_message(error), "danger")
                return render_template("forgot_password.html"), 400
        flash("If that email has a sign-in account, a password reset link has been sent. Existing users signing in for the first time should use their current HabitOS password.", "info")
        return redirect(url_for("auth.login"))
    return render_template("forgot_password.html")


def change_password(user, current, new_password):
    if not csrf_valid():
        raise firebase.AuthError("INVALID_FORM")
    if limited(user["email"]):
        raise firebase.AuthError("TOO_MANY_ATTEMPTS_TRY_LATER")
    result = firebase.sign_in(user["email"], current)
    remote = firebase.account(result["idToken"])
    if remote["localId"] != user.get("firebase_uid") or remote.get("emailVerified") is not True:
        raise firebase.AuthError("INVALID_LOGIN_CREDENTIALS")
    firebase.call("update", {"idToken": result["idToken"], "password": new_password, "returnSecureToken": True})
