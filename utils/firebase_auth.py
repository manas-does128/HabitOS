"""Firebase password API and verification of Google sign-in from the web SDK."""
from functools import partial
import time
import requests
from flask import current_app
from google.auth import exceptions as google_errors
from google.auth.transport.requests import Request
from google.oauth2 import id_token


class AuthError(Exception):
    def __init__(self, code="UNAVAILABLE"):
        self.code = code
        super().__init__(code)


def enabled():
    return current_app.config.get("AUTH_PROVIDER") == "firebase"


def google_enabled():
    return enabled() and current_app.config.get("FIREBASE_GOOGLE_ENABLED", False)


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


def google_account(token):
    """Accept a fresh Firebase Google login for this project, never a client-supplied email."""
    project = current_app.config["FIREBASE_PROJECT_ID"]
    if not token or len(token) > 16384 or token.count(".") != 2:
        raise AuthError("INVALID_ID_TOKEN")
    try:
        with requests.Session() as http:
            transport = partial(Request(session=http), timeout=(3, 6))
            claims = id_token.verify_firebase_token(token, transport, audience=project)
    except google_errors.TransportError:
        raise AuthError("UNAVAILABLE") from None
    except (ValueError, TypeError, KeyError, AttributeError, google_errors.GoogleAuthError):
        raise AuthError("INVALID_ID_TOKEN") from None
    authenticated = claims.get("auth_time")
    if (claims.get("iss") != f"https://securetoken.google.com/{project}"
            or claims.get("aud") != project or not claims.get("sub")
            or not isinstance(claims.get("firebase"), dict)
            or claims["firebase"].get("sign_in_provider") != "google.com"
            or claims.get("email_verified") is not True
            or not isinstance(authenticated, int) or not -30 <= time.time() - authenticated <= 300):
        raise AuthError("INVALID_ID_TOKEN")
    # Check current state too, since the account could have been disabled or changed.
    remote = account(token)
    if (remote["localId"] != claims["sub"] or remote.get("emailVerified") is not True
            or remote["email"].lower() != str(claims.get("email", "")).lower()
            or not any(p.get("providerId") == "google.com" for p in remote.get("providerUserInfo", []))
            or authenticated < int(remote.get("validSince", 0))):
        raise AuthError("INVALID_ID_TOKEN")
    return remote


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
