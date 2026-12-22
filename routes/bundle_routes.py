import base64
import os
import secrets
import re
from io import BytesIO
from pathlib import Path
from datetime import datetime, timezone

from bson import ObjectId
from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   send_file, session, url_for)
from pymongo import ReturnDocument
from requests import RequestException, post

from utils import bundle_payments as payments
from utils.auth import login_required
from utils.db import get_db

bundle_bp = Blueprint("bundle", __name__)


def order_key():
    mode = current_app.config["BUNDLE_MODE"]
    return ("sandbox" if mode == "sandbox" else "live") + ":" + session["user_id"]


def private_kit():
    source = os.getenv("BUNDLE_KIT_PATH")
    try:
        data = Path(source).read_bytes() if source else base64.b64decode(os.getenv("BUNDLE_KIT_B64", ""), validate=True)
    except (OSError, ValueError):
        return None
    return data if data.startswith(b"%PDF-") else None


def has_access():
    return bool(get_db().bundle_orders.find_one({"_id": order_key(), "status": "paid"}, {"_id": 1}))


@bundle_bp.before_request
def validate_post():
    if request.method == "POST" and not secrets.compare_digest(
            session.get("checkout_token", ""), request.form.get("csrf", "") or "missing"):
        abort(403)


@bundle_bp.get("/bundle")
def offer():
    mode = current_app.config["BUNDLE_MODE"]
    region = request.args.get("region", "")
    region = region if region in {"india", "international"} else ""
    order = get_db().bundle_orders.find_one({"_id": order_key()}) if "user_id" in session else None
    token = session.setdefault("checkout_token", secrets.token_urlsafe(32))
    legacy_download = bool(order and order.get("status") == "paid"
                           and order.get("product") != "plus" and private_kit())
    providers = [p for p in ("razorpay", "paypal") if payments.enabled(p, mode)]
    return render_template("bundle.html", order=order, providers=providers, csrf=token, legacy_download=legacy_download,
                           usd=payments.USD_PRICE, sandbox=mode == "sandbox",
                           promo_available=bool(os.getenv("BUNDLE_PROMO_CODE")), region=region,
                           upi_qr=os.getenv("UPI_QR_URL", "/static/images/upi-qr.png"),
                           upi_ready=upi_ready(),
                           claim=get_db().upi_claims.find_one({"_id": order_key()}) if "user_id" in session else None,
                           reviewer=is_reviewer())


@bundle_bp.post("/bundle/redeem")
@login_required
def redeem():
    configured = os.getenv("BUNDLE_PROMO_CODE", "").strip()
    supplied = request.form.get("promo_code", "").strip()
    if not configured or not supplied or not secrets.compare_digest(configured.casefold(), supplied.casefold()):
        flash("That promo code isn't valid.", "warning")
        return redirect(url_for("bundle.offer"), 303)
    key = order_key()
    orders = get_db().bundle_orders
    grant = {"status": "paid", "product": "plus", "provider": "promo", "mode": current_app.config["BUNDLE_MODE"],
             "promo": "redeemed", "currency": "USD", "amount": "0.00"}
    existing = orders.find_one({"_id": key})
    if not existing:
        orders.update_one({"_id": key}, {"$setOnInsert": grant, "$currentDate": {"paid_at": True}}, upsert=True)
    elif existing.get("status") != "paid":
        orders.update_one({"_id": key, "status": {"$ne": "paid"}},
                          {"$set": grant, "$currentDate": {"paid_at": True}})
    flash("Promo code applied. Your HabitOS Plus access is ready.", "success")
    return redirect(url_for("bundle.offer"), 303)


@bundle_bp.post("/bundle/start/<provider>")
@login_required
def start(provider):
    mode = current_app.config["BUNDLE_MODE"]
    if provider != "paypal" or request.form.get("region") != "international":
        abort(400)
    if not payments.enabled(provider, mode):
        abort(503)
    orders = get_db().bundle_orders
    # A single purchase slot prevents a second checkout across providers or tabs.
    order = orders.find_one_and_update({"_id": order_key()}, {"$setOnInsert": {
        "reference": str(ObjectId()), "status": "pending", "provider": provider, "product": "plus",
        "mode": mode, "usd": payments.USD_PRICE}}, upsert=True, return_document=ReturnDocument.AFTER)
    if order["provider"] != provider and not order.get("remote_id") and order["status"] == "pending":
        # No redirect was issued yet. Invalidate the old reference before switching.
        replacement = orders.find_one_and_update(
            {"_id": order["_id"], "reference": order["reference"], "status": "pending", "remote_id": {"$exists": False}},
            {"$set": {"provider": provider, "reference": str(ObjectId())}}, return_document=ReturnDocument.AFTER)
        if replacement:
            order = replacement
    if order["status"] == "paid" or order["provider"] != provider:
        return redirect(url_for("bundle.offer"), 303)
    if not order.get("remote_id"):
        origin = current_app.config["BUNDLE_ORIGIN"]
        try:
            opened = payments.create_checkout(order, origin + url_for("bundle.returned"), origin + url_for("bundle.offer"))
        except (RequestException, KeyError, ValueError, payments.CheckoutError) as error:
            response = getattr(error, "response", None)
            codes = []
            if response is not None:
                try:
                    body = response.json()
                    if isinstance(body, dict):
                        candidates = [body.get("name"), body.get("error")]
                        details = body.get("details", [])
                        if isinstance(details, list):
                            candidates += [item.get("issue") for item in details if isinstance(item, dict)]
                        codes = [value for value in candidates if isinstance(value, str)
                                 and re.fullmatch(r"[A-Za-z_]{1,100}", value)]
                except ValueError:
                    pass
            current_app.logger.warning("%s checkout creation failed (%s, HTTP=%s, codes=%s)",
                                       provider, type(error).__name__,
                                       getattr(response, "status_code", None), ",".join(codes))
            flash(f"{provider.title()} couldn't open checkout. Please try again. If it keeps failing, contact support.", "warning")
            return redirect(url_for("bundle.offer"), 303)
        result = orders.update_one({"_id": order_key(), "reference": order["reference"], "status": "pending"},
                                   {"$set": opened})
        if not result.matched_count:
            return redirect(url_for("bundle.offer"), 303)
        order.update(opened)
    return redirect(order["checkout_url"], 303)


@bundle_bp.get("/bundle/return")
@login_required
def returned():
    # Provider query strings never establish access. Verify the saved order via POST.
    token = session.setdefault("checkout_token", secrets.token_urlsafe(32))
    return render_template("bundle_return.html", csrf=token)


@bundle_bp.post("/bundle/check")
@login_required
def check():
    orders = get_db().bundle_orders
    order = orders.find_one({"_id": order_key(), "status": "pending"})
    if order and order.get("remote_id"):
        try:
            status = payments.payment_status(order)
        except (RequestException, KeyError, ValueError, payments.CheckoutError):
            flash("Your payment could not be checked yet. Use Check payment to retry.", "warning")
        else:
            query = {"_id": order["_id"], "reference": order["reference"], "status": "pending"}
            if status == "paid":
                orders.update_one(query, {"$set": {"status": "paid"}, "$currentDate": {"paid_at": True}})
            elif status == "expired":
                orders.delete_one(query)
                flash("That checkout expired. You can start again.", "info")
            else:
                flash("Payment is still pending. You can resume your checkout.", "info")
    return redirect(url_for("bundle.offer"), 303)


@bundle_bp.get("/bundle/kit")
@login_required
def kit():
    if not has_access():
        abort(403)
    pdf = private_kit()
    if not pdf:
        abort(503)
    response = send_file(BytesIO(pdf), mimetype="application/pdf", as_attachment=True,
                         download_name="SprintSpace-Habit-Starter-Kit.pdf")
    response.headers["Cache-Control"] = "private, no-store"
    return response


def is_reviewer():
    from utils.auth import get_current_user
    allowed = {value.strip().lower() for value in os.getenv("UPI_REVIEWER_EMAILS", "").split(",") if value.strip()}
    if not allowed or "user_id" not in session:
        return False
    user = get_current_user()
    return bool(user and user.get("email_verified") is True and user.get("email", "").lower() in allowed)


def upi_ready():
    return all(os.getenv(key, "").strip() for key in
               ("UPI_REVIEWER_EMAILS",))


@bundle_bp.post("/bundle/upi/claim")
@login_required
def upi_claim():
    if request.form.get("region") != "india" or not upi_ready():
        abort(400)
    reference = request.form.get("reference", "").strip()
    if not re.fullmatch(r"[0-9]{12}", reference):
        flash("Enter the 12-digit UPI transaction reference from your payment app.", "warning")
        return redirect(url_for("bundle.offer", region="india"), 303)
    claims = get_db().upi_claims
    # One claim per account; submissions cannot create paid access or replace reviewed claims.
    result = claims.update_one({"_id": order_key()}, {"$setOnInsert": {
        "user_id": session["user_id"], "reference": reference,
        "status": "pending", "amount": "150.00", "currency": "INR",
        "created_at": datetime.now(timezone.utc)}}, upsert=True)
    if result.upserted_id is not None:
        try:
            response = post(
                "https://api.resend.com/emails",
                headers={"Authorization": "Bearer " + os.getenv("RESEND_API_KEY", ""),
                         "Idempotency-Key": "upi-review-" + order_key()},
                json={"from": os.getenv("RESEND_FROM_EMAIL", ""),
                      "to": [email.strip() for email in os.environ["UPI_REVIEWER_EMAILS"].split(",") if email.strip()],
                      "subject": "HabitOS UPI payment awaiting review",
                      "text": "A customer submitted a UPI payment reference. Check your bank receipt and review the submission at "
                              + current_app.config["BUNDLE_ORIGIN"].rstrip("/") + "/bundle/upi/review"},
                timeout=6)
            response.raise_for_status()
        except RequestException:
            current_app.logger.warning("UPI claim saved but reviewer email delivery failed.")
    flash("Payment submitted for review. Access unlocks after receipt is confirmed.", "info")
    return redirect(url_for("bundle.offer", region="india"), 303)


@bundle_bp.get("/bundle/upi/review")
@login_required
def upi_review():
    if not is_reviewer():
        abort(403)
    return render_template("upi_review.html", claims=list(get_db().upi_claims.find({"status": "pending"}).limit(100)),
                           csrf=session.setdefault("checkout_token", secrets.token_urlsafe(32)))


@bundle_bp.post("/bundle/upi/approve")
@login_required
def upi_approve():
    if not is_reviewer():
        abort(403)
    if request.form.get("confirmed") != "yes":
        abort(400)
    db = get_db()
    claim = db.upi_claims.find_one({"_id": request.form.get("claim_id"), "status": "pending"})
    if not claim:
        abort(400)
    # Unique receipt record stops the same reference unlocking different accounts.
    receipt = db.upi_receipts.find_one_and_update(
        {"_id": claim["reference"]}, {"$setOnInsert": {"claim_id": claim["_id"]}},
        upsert=True, return_document=ReturnDocument.AFTER)
    if receipt["claim_id"] != claim["_id"]:
        flash("This reference has already been used for another account.", "warning")
        return redirect(url_for("bundle.upi_review"), 303)
    db.bundle_orders.update_one({"_id": claim["_id"]}, {"$setOnInsert": {"status": "pending"}}, upsert=True)
    db.bundle_orders.update_one({"_id": claim["_id"], "status": {"$ne": "paid"}}, {"$set": {
        "status": "paid", "product": "plus", "provider": "upi", "currency": "INR", "amount": "150.00",
        "paid_at": datetime.now(timezone.utc), "reviewed_by": session["user_id"]}})
    db.upi_claims.update_one({"_id": claim["_id"]}, {"$set": {"status": "approved"}})
    flash("Payment confirmed and account unlocked.", "success")
    return redirect(url_for("bundle.upi_review"), 303)
