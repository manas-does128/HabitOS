# HabitOS

HabitOS is a Flask and MongoDB productivity app for students and developers. Track habits, organize tasks, and review your progress in one dashboard.

[Open HabitOS](https://habitos-1.onrender.com)

- [Features](#features)
- [Preview](#preview)
- [Install HabitOS](#install-habitos)
- [Run locally](#run-locally)
- [Developer reference](#developer-reference)
- [Deployment options](#deployment-options)
- [License](#license)

## Features

- **Habits:** Track streaks and completion rates, and view activity on a calendar heatmap.
- **Tasks:** Organize work on a drag-and-drop board with saved links and file attachments.
- **Analytics:** See weekly and monthly habit activity and task completions.
- **Reminders:** Enable notifications in a supported browser. Receiving reminders after closing the app requires a configured OneSignal Web Push setup and a registered device.
- **Profile:** View your stats and manage account settings.

## Preview

<p align="center">
  <img src="Dashboard.png" alt="Dashboard" width="48%"/>
  <img src="Habits.png" alt="Habit tracker" width="48%"/>
</p>

<p align="center">
  <img src="Tasks.png" alt="Tasks board" width="48%"/>
  <img src="Analytics.png" alt="Analytics dashboard" width="48%"/>
</p>

## Install HabitOS

Open the live app and select **Install app**. HabitOS opens the browser’s install prompt when available; otherwise it shows installation instructions. In browsers that report a successful installation, HabitOS remembers it and hides the install controls.

## Run locally

**Requirements:** Python 3.10+ and a MongoDB instance.

```bash
git clone https://github.com/manas-does128/HabitOS.git
cd HabitOS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a private `.env.local` in the project root:

```dotenv
MONGO_URI=mongodb://localhost:27017/habitos
SECRET_KEY=replace-with-a-long-random-secret
```

For MongoDB Atlas, use your Atlas connection string and allow your development IP in Atlas. Do not commit `.env.local`.

```bash
python app.py
```

Open [localhost:5000](http://localhost:5000).

## Developer reference

### Tech stack

| Layer | Technology |
|-------|-----------|
| Backend | Flask (Python 3.10+) |
| Database | MongoDB Atlas + PyMongo |
| Auth | Flask sessions; bcrypt (legacy) or Firebase Authentication |
| Frontend | HTML5, CSS3, Vanilla JS |
| Charts | Chart.js |

### Project layout

| Path | Purpose |
| --- | --- |
| `app.py` | Flask application setup and blueprint registration |
| `routes/` | App features, authentication, and reminder endpoints |
| `utils/` | Database, authentication, and feature helpers |
| `templates/` | Jinja templates |
| `static/` | Styles, scripts, and install assets |
| `tests/` | Automated tests |

### MongoDB collections

| Collection | Purpose |
|-----------|---------|
| `users` | Account data |
| `habits` | Habit definitions + completion dates |
| `tasks` | Kanban tasks |

### API endpoints

| Method | Route | Description |
|--------|-------|-------------|
| POST | `/habits/complete/<id>` | Toggle today's completion |
| POST | `/tasks/add` | Add a task with optional due date, reminder and files (form data) |
| POST | `/tasks/update/<id>` | Edit details or change status (form data or JSON) |
| GET | `/profile/export` | Download personal planner data as JSON |
| GET | `/analytics/data` | Analytics data JSON |

## Daily planning

Today shows every open task and suggests one next step. Completing a task frees one
of the two open slots on the free plan. Reopening requires an available slot.
A reminder is optional and fires on the selected calendar date in each subscribed
device’s local time. Task notifications use the same OneSignal dispatch as habits.

Analytics compares the last seven complete tracking days with the preceding seven.
Tracking days begin at 2 AM local time. The report uses current schedules and
creation/archive dates. Older completed tasks without an exact completion time
use their last known update. Profile exports include attachment metadata only.

## Owner analytics

Set `ADMIN_ANALYTICS_EMAIL` to one verified Firebase account on the server.
Only that account can open **Profile → Admin analytics** at `/admin/analytics`.
An empty setting disables access and activity collection. Payment reviewer
permissions do not grant access.

Daily usage counts one signed-in account per day starting at 2 AM in Asia/Kolkata.
Opening the planner, resuming it on another day or making a tracked change counts.
Sign-in, automatic requests and public page visits alone do not. The report excludes
the owner, shows one usage status per username for each day and keeps promotional
access separate from paid orders. The daily collection stores account IDs, day
and feature flags with a 75-day expiry. It contains no planner text or sign-in log.
The seven-day return rate includes accounts created since tracking began whose
seventh day has finished within the last 30 days. Day 1 and 30 follow the same rule.

## Deployment options

### HabitOS Plus

See [merchant setup](BUNDLE.md) for manual UPI review, PayPal and previous purchases.

### Public email verification without a custom mail domain

Set `AUTH_PROVIDER=firebase`, `FIREBASE_API_KEY` (the project's Web API key), and
`FIREBASE_PROJECT_ID` in the hosting environment. Keep `SECRET_KEY` stable and
set `BUNDLE_ORIGIN` to the public HTTPS origin. Enable Email/Password in Firebase
Authentication and add the site hostname to Authentication → Settings → Authorized
domains. Firebase's default verification and password-reset email templates work
without buying a custom domain. The Spark plan has sending quotas; consult the
[official limits](https://firebase.google.com/docs/auth/limits).

Passwords are checked by Firebase's HTTPS API. The server checks `emailVerified`
from Firebase before issuing an HTTP-only Flask session. Provider tokens are not
stored in browser cookies. Existing accounts migrate on their next password sign-in;
they must confirm their email before access. Matching verified email ownership links
the Firebase identity to the existing MongoDB user ID, retaining habits, tasks and
purchases. Old password hashes are removed once the migration is verified. Existing
sessions must sign in again after switching providers. A new account should use its
email for its first sign-in; its username is saved locally after verification.

Failed email delivery leaves the Firebase account available for retry. On the login
page enter the email and password and select **Resend verification email**. Password
reset is available from **Forgot password?**. No Resend credentials or SMTP setup are
used when Firebase authentication is enabled. Switching back to legacy auth does not
restore removed password hashes; keep Firebase configured for migrated accounts.

### Continue with Google

In the same Firebase project, enable Google under Authentication → Sign-in method,
choose a support email, and authorize the production hostname. Keep the setting
to link accounts using the same email. Set `FIREBASE_GOOGLE_ENABLED=true` and
redeploy to enable the button on both login and registration. Leave the setting
off to keep email sign-in only. The browser SDK uses the project's public
[Firebase web API key](https://firebase.google.com/docs/projects/api-keys)
from `FIREBASE_API_KEY`. Only use a Firebase browser key restricted to Firebase
APIs here. No service account, OAuth client secret or private key is needed.

The popup keeps Firebase credentials in memory. HabitOS verifies the Firebase
ID token and checks the current account before issuing its usual session.
Google must confirm the email and the project and Firebase user ID must match.
Existing users should select the Google account with their HabitOS email.
If a popup is blocked, allow popups for HabitOS or use the email form.

Run auth regression checks without production credentials:
`python -m pip install -r requirements-dev.txt` then
`python -m unittest discover -s tests -v`. These use a mock database/provider and
cover verified/unverified access, existing data retention, migration, reset/retry,
CSRF, rate limits and provider outages. A real inbox verification remains a deployment
acceptance check.

## License

The README identifies the license as MIT. The repository does not currently include a separate license file.
