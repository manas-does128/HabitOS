import base64
import os
import secrets
from io import BytesIO
from pathlib import Path

from bson import ObjectId
from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   send_file, session, url_for)
from pymongo import ReturnDocument
from requests import RequestException

from utils import bundle_payments as payments
from utils.auth import login_required
from utils.db import get_db

bundle_bp = Blueprint("bundle", __name__)
APP_AREAS = {"habits", "tasks", "dashboard", "analytics", "profile"}


def order_key():
    return current_app.config["BUNDLE_MODE"] + ":" + session["user_id"]


def private_kit():
    source = os.getenv("BUNDLE_KIT_PATH")
    try:
        data = Path(source).read_bytes() if source else base64.b64decode(os.getenv("BUNDLE_KIT_B64", ""), validate=True)
    except (OSError, ValueError):
        return None
    return data if data.startswith(b"%PDF-") else None


def has_access():
    return bool(get_db().bundle_orders.find_one({"_id": order_key(), "status": "paid"}, {"_id": 1}))


@bundle_bp.before_app_request
def require_bundle():
    if (request.blueprint in APP_AREAS and "user_id" in session
            and current_app.config["BUNDLE_MODE"] != "off" and not has_access()):
        return redirect(url_for("bundle.offer"), code=303)


@bundle_bp.before_request
def validate_post():
    if request.method == "POST" and not secrets.compare_digest(
            session.get("checkout_token", ""), request.form.get("csrf", "") or "missing"):
        abort(403)


@bundle_bp.get("/bundle")
def offer():
    mode = current_app.config["BUNDLE_MODE"]
    order = get_db().bundle_orders.find_one({"_id": order_key()}) if "user_id" in session else None
    token = session.setdefault("checkout_token", secrets.token_urlsafe(32))
    ready = bool(private_kit())
    providers = [p for p in ("razorpay", "paypal") if ready and payments.enabled(p, mode)]
    return render_template("bundle.html", order=order, providers=providers, csrf=token,
                           usd=payments.USD_PRICE, sandbox=mode == "sandbox")


@bundle_bp.post("/bundle/start/<provider>")
@login_required
def start(provider):
    mode = current_app.config["BUNDLE_MODE"]
    if not payments.enabled(provider, mode) or not private_kit():
        abort(503)
    orders = get_db().bundle_orders
    # A single purchase slot prevents a second checkout across providers or tabs.
    order = orders.find_one_and_update({"_id": order_key()}, {"$setOnInsert": {
        "reference": str(ObjectId()), "status": "pending", "provider": provider,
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
        except (RequestException, KeyError, ValueError, payments.CheckoutError):
            flash("Checkout could not be opened. Please retry with the same provider.", "warning")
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
