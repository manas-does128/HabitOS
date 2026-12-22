import re
from utils import firebase_auth
from routes import firebase_routes
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from flask import Blueprint, current_app, render_template, request, redirect, url_for, session, flash
from utils.db import get_db
from models.user_model import create_user, check_password
from utils.email_service import send_verification_email

auth_bp = Blueprint("auth", __name__)

def _verification_token(email):
    return URLSafeTimedSerializer(current_app.secret_key, salt="habitos-email-verification").dumps(email)

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if firebase_auth.enabled():
        if "user_id" in session:
            return redirect(url_for("dashboard.index"))
        return firebase_routes.login()
    if "user_id" in session:
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        # Detect email vs username
        if "@" in identifier:
            user = db.users.find_one({"email": identifier.lower()})
        else:
            user = db.users.find_one({"username": identifier})
            if not user:
                user = db.users.find_one({"username": {"$regex": f"^{re.escape(identifier)}$", "$options": "i"}})
        if user and user.get("password") and check_password(user["password"], password):
            if not user.get("email_verified", False):
                flash("Verify your email before signing in.", "warning")
                return render_template("login.html", unverified_email=user.get("email", ""))
            session["user_id"] = str(user["_id"])
            session["username"] = user["username"]
            flash(f"Welcome back, {user['username']}! 🚀", "success")
            return redirect(url_for("dashboard.index"))
        flash("Invalid credentials. Check your email/username and password.", "danger")
    return render_template("login.html")

@auth_bp.post("/auth/google")
def google_login():
    if not firebase_auth.google_enabled():
        return {"error": "Google sign-in is unavailable. Use your email and password."}, 404
    if "user_id" in session:
        return {"redirect": url_for("dashboard.index")}
    return firebase_routes.google_login()


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if firebase_auth.enabled():
        if "user_id" in session:
            return redirect(url_for("dashboard.index"))
        return firebase_routes.register()
    if "user_id" in session:
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        db = get_db()
        if not username or not email or not password:
            flash("All fields are required.", "danger")
            return render_template("register.html")
        if password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("register.html")
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return render_template("register.html")
        if db.users.find_one({"email": email}):
            flash("Email already registered.", "danger")
            return render_template("register.html")
        if db.users.find_one({"username": username}):
            flash("Username already taken.", "danger")
            return render_template("register.html")
        if not current_app.config.get("RESEND_API_KEY") or not current_app.config.get("RESEND_FROM_EMAIL"):
            flash("Email verification is temporarily unavailable. Please try again later.", "danger")
            return render_template("register.html")
        user_doc = create_user(username, email, password)
        result = db.users.insert_one(user_doc)
        try:
            send_verification_email(email, _verification_token(email))
        except Exception:
            db.users.delete_one({"_id": result.inserted_id})
            current_app.logger.exception("Could not send verification email")
            flash("We could not send your verification email. Please try again.", "danger")
            return render_template("register.html")
        flash("Check your inbox for the verification link before signing in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("register.html")

@auth_bp.route("/verify-email/<token>")
def verify_email(token):
    if firebase_auth.enabled():
        flash("Please sign in and use the latest verification email.", "info")
        return redirect(url_for("auth.login"))
    serializer = URLSafeTimedSerializer(current_app.secret_key, salt="habitos-email-verification")
    try:
        email = serializer.loads(token, max_age=86400)
    except SignatureExpired:
        flash("Verification link expired. Request a new one.", "warning")
        return redirect(url_for("auth.login"))
    except BadSignature:
        flash("Invalid verification link.", "danger")
        return redirect(url_for("auth.login"))
    result = get_db().users.update_one({"email": email}, {"$set": {"email_verified": True}})
    flash("Email verified. You can sign in now." if result.matched_count else "Account not found.", "success")
    return redirect(url_for("auth.login"))

@auth_bp.route("/resend-verification", methods=["POST"])
def resend_verification():
    if firebase_auth.enabled():
        flash("Enter your email and password, then choose Resend verification email.", "info")
        return redirect(url_for("auth.login"))
    email = request.form.get("email", "").strip().lower()
    user = get_db().users.find_one({"email": email}) if email else None
    if user and not user.get("email_verified", False):
        try:
            send_verification_email(email, _verification_token(email))
        except Exception:
            current_app.logger.exception("Could not resend verification email")
    flash("If the address has an unverified account, a new link has been sent.", "info")
    return redirect(url_for("auth.login"))

@auth_bp.route("/logout")
def logout():
    from routes.push import disconnect
    disconnect()
    session.clear()
    flash("You've been logged out.", "info")
    return redirect(url_for("auth.login"))

@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if not firebase_auth.enabled():
        return redirect(url_for("auth.login"))
    return firebase_routes.forgot_password()
