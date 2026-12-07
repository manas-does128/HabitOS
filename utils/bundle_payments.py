"""Hosted checkout. Only persisted order IDs are sent to provider status APIs."""
import os
from decimal import Decimal
from urllib.parse import urlsplit

import requests

PRODUCT = "HabitOS access + SprintSpace Habit Starter Kit"
INR_PAISE = 15000
USD_PRICE = "1.61"


class CheckoutError(Exception):
    pass


def enabled(provider, mode):
    if mode not in {"live", "sandbox"}:
        return False
    if provider == "razorpay":
        prefix = "rzp_live_" if mode == "live" else "rzp_test_"
        return os.getenv("RAZORPAY_KEY_ID", "").startswith(prefix) and bool(os.getenv("RAZORPAY_KEY_SECRET"))
    return provider == "paypal" and bool(os.getenv("PAYPAL_CLIENT_ID") and os.getenv("PAYPAL_CLIENT_SECRET"))


def paypal_api(mode, method, path, **kwargs):
    host = "https://api-m.paypal.com" if mode == "live" else "https://api-m.sandbox.paypal.com"
    token = requests.post(host + "/v1/oauth2/token", data={"grant_type": "client_credentials"},
                          auth=(os.environ["PAYPAL_CLIENT_ID"], os.environ["PAYPAL_CLIENT_SECRET"]), timeout=12)
    token.raise_for_status()
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = "Bearer " + token.json()["access_token"]
    return requests.request(method, host + path, headers=headers, timeout=15, **kwargs)


def razor_api(method, path="", **kwargs):
    return requests.request(method, "https://api.razorpay.com/v1/payment_links" + path,
                            auth=(os.environ["RAZORPAY_KEY_ID"], os.environ["RAZORPAY_KEY_SECRET"]),
                            timeout=15, **kwargs)


def checked_instructions(remote_id, url):
    if not remote_id or urlsplit(url).scheme != "https":
        raise CheckoutError("The provider could not open checkout. Please try again.")
    return {"remote_id": remote_id, "checkout_url": url}


def create_checkout(order, return_url, cancel_url):
    reference = order["reference"]
    if order["provider"] == "razorpay":
        # Recover the same link if the first response was lost.
        lookup = razor_api("GET", params={"reference_id": reference})
        lookup.raise_for_status()
        link = next((x for x in lookup.json()["payment_links"] if x["reference_id"] == reference), None)
        if link is None:
            response = razor_api("POST", json={
                "amount": INR_PAISE, "currency": "INR", "description": PRODUCT, "reference_id": reference,
                "accept_partial": False, "callback_url": return_url, "callback_method": "get",
            })
            response.raise_for_status()
            link = response.json()
        return checked_instructions(link["id"], link["short_url"])

    response = paypal_api(order["mode"], "POST", "/v2/checkout/orders",
                          headers={"PayPal-Request-Id": reference}, json={
        "intent": "CAPTURE",
        "purchase_units": [{"reference_id": reference, "custom_id": reference, "description": PRODUCT,
                            "amount": {"currency_code": "USD", "value": order["usd"]}}],
        "payment_source": {"paypal": {"experience_context": {
            "shipping_preference": "NO_SHIPPING", "user_action": "PAY_NOW",
            "return_url": return_url, "cancel_url": cancel_url,
        }}},
    })
    response.raise_for_status()
    body = response.json()
    href = next((l["href"] for l in body["links"] if l["rel"] in {"approve", "payer-action"}), "")
    return checked_instructions(body["id"], href)


def payment_status(order):
    """Return paid, pending or expired after checking the merchant's account."""
    reference, remote = order["reference"], order["remote_id"]
    if order["provider"] == "razorpay":
        response = razor_api("GET", "/" + remote)
        response.raise_for_status()
        link = response.json()
        if link["id"] != remote or link["reference_id"] != reference:
            raise CheckoutError("The order reference did not match.")
        if link["status"] in {"expired", "cancelled"}:
            return "expired"
        if (link["status"] == "paid" and link["currency"] == "INR"
                and link["amount_paid"] == link["amount"] == INR_PAISE):
            return "paid"
        return "pending"

    path = "/v2/checkout/orders/" + remote
    response = paypal_api(order["mode"], "GET", path)
    if response.status_code == 404 and any(
            item.get("issue") == "INVALID_RESOURCE_ID" for item in response.json().get("details", [])):
        return "expired"
    response.raise_for_status()
    body = response.json()
    units = body.get("purchase_units", [])
    if body["id"] != remote or len(units) != 1 or units[0].get("custom_id") != reference:
        raise CheckoutError("The order reference did not match.")
    expected = Decimal(order["usd"])
    def matches(amount):
        return amount.get("currency_code") == "USD" and Decimal(amount["value"]) == expected
    if not matches(units[0]["amount"]):
        raise CheckoutError("The order amount did not match.")
    if body["status"] == "VOIDED":
        return "expired"
    if body["status"] == "APPROVED":
        capture = paypal_api(order["mode"], "POST", path + "/capture", json={},
                             headers={"PayPal-Request-Id": reference + "-capture"})
        if capture.status_code != 422:
            capture.raise_for_status()
        response = paypal_api(order["mode"], "GET", path)
        response.raise_for_status()
        body = response.json()
    if body["status"] == "COMPLETED" and body["id"] == remote:
        unit = body["purchase_units"][0]
        for receipt in unit.get("payments", {}).get("captures", []):
            if unit.get("custom_id") == reference and receipt["status"] == "COMPLETED" and matches(receipt["amount"]):
                return "paid"
    return "pending"
