"""Small compatibility endpoint for old Render bookmarks. No database is opened."""
from flask import Flask, Response, redirect, request

DESTINATION = "https://habitosdaily.web.app/"
PAGES = {
    "habits": "habits", "dashboard": "today", "tasks": "tasks", "kanban": "tasks",
    "dsa": "tasks", "analytics": "analytics", "profile": "profile",
}

def forwarding_app():
    app = Flask(__name__, static_folder=None)

    @app.after_request
    def private(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.before_request
    def moved():
        # Never replay forms, credentials, query strings or subscription IDs on the new host.
        if request.method not in {"GET", "HEAD"} or request.path.startswith("/push/"):
            return {"error": "HabitOS has moved. Reopen your planner at " + DESTINATION}, 410
        if request.path == "/sw.js":
            return Response("self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()));"
                            "self.addEventListener('activate',e=>e.waitUntil(self.registration.unregister()));",
                            mimetype="application/javascript")
        page = PAGES.get(request.path.strip("/").split("/", 1)[0], "today")
        return redirect(DESTINATION + "#" + page, code=302)

    return app
