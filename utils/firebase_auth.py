"""Firebase's HTTPS password API; no admin key or browser token storage needed."""
import requests
from flask import current_app


class AuthError(Exception):
    def __init__(self, code="UNAVAILABLE"):
        self.code = code
        super().__init__(code)


def enabled():
    return current_app.config.get("AUTH_PROVIDER") == "firebase"


def call(action, payload):
    key = current_app.config.get("FIREBASE_API_KEY")
    if not key:
        raise AuthError("UNAVAILABLE")
    try:
        response = requests.post(
            f"https://identitytoolkit.googleapis.com/v1/accounts:{action}",
            params={"key": key}, json=payload, timeout=(5, 15),
        )
        data = response.json()
    except (requests.RequestException, ValueError):
        # Never log a request URL, password, token or provider response.
        raise AuthError("UNAVAILABLE") from None
    if not isinstance(data, dict):
        raise AuthError("UNAVAILABLE")
    if not response.ok:
        error = data.get("error", {})
        code = str(error.get("message", "UNAVAILABLE")).split(" : ")[0] if isinstance(error, dict) else "UNAVAILABLE"
        raise AuthError(code)
    return data


def sign_in(email, password):
    return call("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})


def sign_up(email, password, username):
    result = call("signUp", {"email": email, "password": password, "returnSecureToken": True})
    call("update", {"idToken": result["idToken"], "displayName": username})
    return result


def account(token):
    users = call("lookup", {"idToken": token}).get("users", [])
    if not isinstance(users, list) or len(users) != 1 or not isinstance(users[0], dict):
        raise AuthError("INVALID_ID_TOKEN")
    user = users[0]
    if user.get("disabled") or not user.get("localId") or not user.get("email"):
        raise AuthError("INVALID_ID_TOKEN")
    return user


def send_verification(token):
    payload = {"requestType": "VERIFY_EMAIL", "idToken": token}
    origin = current_app.config.get("BUNDLE_ORIGIN")
    if origin:
        payload["continueUrl"] = origin + "/login"
    call("sendOobCode", payload)


def reset_password(email):
    payload = {"requestType": "PASSWORD_RESET", "email": email}
    origin = current_app.config.get("BUNDLE_ORIGIN")
    if origin:
        payload["continueUrl"] = origin + "/login"
    call("sendOobCode", payload)
