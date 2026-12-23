import os
import re
import secrets
from urllib.parse import urlsplit
from datetime import timedelta
from flask import Flask, redirect, url_for, session, request
from dotenv import load_dotenv
from utils.db import init_db

load_dotenv(".env.local")

def create_app():
    # Legacy Render only. Keep the original local app available for recovery and tests.
    if os.getenv("RENDER_EXTERNAL_HOSTNAME") == "habitos-1.onrender.com":
        from firebase_redirect import forwarding_app
        return forwarding_app()
    app = Flask(__name__)
    mode = os.getenv("BUNDLE_MODE", "off")
    if mode not in {"off", "sandbox", "live"}:
        raise ValueError("Invalid BUNDLE_MODE")
    secret = os.getenv("SECRET_KEY", "")
    if mode != "off" and (len(secret) < 32 or not os.getenv("MONGO_URI")):
        raise ValueError("Configure a fresh SECRET_KEY and MONGO_URI before enabling checkout.")
    origin = os.getenv("BUNDLE_ORIGIN", os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
    parsed = urlsplit(origin)
    if mode != "off" and (parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username):
        raise ValueError("Set BUNDLE_ORIGIN to the public HTTPS site origin.")
    app.config.update(BUNDLE_MODE=mode, BUNDLE_ORIGIN=origin, MAX_CONTENT_LENGTH=10 * 1024 * 1024,
                      SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(mode != "off"))
    measurement_id = os.getenv("GA_MEASUREMENT_ID", "").strip()
    app.config["GA_MEASUREMENT_ID"] = measurement_id if re.fullmatch(r"G-[A-Z0-9]+", measurement_id) else ""
    app.config["RESEND_API_KEY"] = os.getenv("RESEND_API_KEY", "")
    app.config["RESEND_FROM_EMAIL"] = os.getenv("RESEND_FROM_EMAIL", "")
    app.config["AUTH_PROVIDER"] = os.getenv("AUTH_PROVIDER", "legacy")
    app.config["FIREBASE_API_KEY"] = os.getenv("FIREBASE_API_KEY", "")
    app.config["FIREBASE_PROJECT_ID"] = os.getenv("FIREBASE_PROJECT_ID", "")
    app.config["FIREBASE_GOOGLE_ENABLED"] = os.getenv("FIREBASE_GOOGLE_ENABLED", "").lower() == "true"
    if app.config["AUTH_PROVIDER"] not in {"legacy", "firebase"}:
        raise ValueError("Invalid AUTH_PROVIDER")
    if app.config["AUTH_PROVIDER"] == "firebase":
        if not all((app.config["FIREBASE_API_KEY"], app.config["FIREBASE_PROJECT_ID"], secret)):
            raise ValueError("Configure Firebase and a persistent SECRET_KEY before enabling sign-in.")
        app.config.update(SESSION_COOKIE_SECURE=origin.startswith("https://"),
                          PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
    app.secret_key = secret or secrets.token_hex(32)
    app.config["MONGO_URI"] = os.getenv("MONGO_URI", "mongodb://localhost:27017/habitos")

    # Initialize DB
    init_db(app)

    # Register blueprints
    from routes.auth_routes import auth_bp
    from routes.dashboard_routes import dashboard_bp
    from routes.habit_routes import habit_bp
    from routes.task_routes import task_bp
    from routes.analytics_routes import analytics_bp
    from routes.profile_routes import profile_bp

    from routes.push import push
    app.register_blueprint(push)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(habit_bp)
    app.register_blueprint(task_bp)
    app.register_blueprint(analytics_bp)
    from routes.bundle_routes import bundle_bp
    app.register_blueprint(bundle_bp)
    app.register_blueprint(profile_bp)

    @app.before_request
    def require_current_auth():
        if (app.config["AUTH_PROVIDER"] == "firebase" and "user_id" in session
                and session.get("auth_provider") != "firebase"):
            session.clear()

    @app.context_processor
    def authentication_context():
        from routes.firebase_routes import csrf_token
        return {"firebase_enabled": app.config["AUTH_PROVIDER"] == "firebase", "auth_csrf_token": csrf_token}

    @app.after_request
    def protect_auth_responses(response):
        if request.endpoint and (request.endpoint.startswith("auth.") or request.endpoint == "profile.change_password"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def plan_context():
        from utils.plans import is_paid
        return {"paid_plan": "user_id" in session and is_paid()}

    @app.context_processor
    def analytics_context():
        return {"ga_measurement_id": app.config["GA_MEASUREMENT_ID"]}

    @app.route("/")
    def index():
        return redirect(url_for("dashboard.index" if "user_id" in session else "bundle.offer"))

    @app.get("/sw.js")
    def service_worker():
        response = app.send_static_file("sw.js")
        response.headers["Cache-Control"] = "no-cache"
        response.headers["Service-Worker-Allowed"] = "/"
        return response

    @app.after_request
    def fresh_pages(response):
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store"
        return response

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")), debug=False)
