import requests
from flask import current_app, url_for


def send_verification_email(recipient, token):
    response = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {current_app.config['RESEND_API_KEY']}",
                 "Content-Type": "application/json"},
        json={
            "from": current_app.config["RESEND_FROM_EMAIL"],
            "to": [recipient],
            "subject": "Verify your HabitOS email",
            "html": f'<p>Confirm your email to sign in to HabitOS.</p><p><a href="{url_for("auth.verify_email", token=token, _external=True)}">Verify email</a></p><p>This link expires in 24 hours.</p>',
        },
        timeout=15,
    )
    if not response.ok:
        raise RuntimeError(f"Resend rejected the verification email ({response.status_code}).")
