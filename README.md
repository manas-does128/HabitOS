# HabitOS 🚀

> Productivity platform for students and developers to manage habits, tasks, links and files in one place.

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/Flask-Backend-black?logo=flask"/>
  <img src="https://img.shields.io/badge/MongoDB-Atlas-47A248?logo=mongodb&logoColor=white"/>
  <img src="https://img.shields.io/badge/Status-Active_Development-success"/>
</p>

## Table of Contents

- [Preview](#preview)
- [Live Demo](#live-demo)
- [🚀 Features](#features)
- [🛠 Tech Stack](#tech-stack)
- [⚙️ Setup](#setup)
- [📂 Project Structure](#project-structure)
- [🗄 MongoDB Collections](#mongodb-collections)
- [🔌 API Endpoints](#api-endpoints)
- [Bundle checkout](#bundle-checkout)
- [License](#license)

## Preview

<p align="center">
  <img src="Dashboard.png" alt="Dashboard" width="48%"/>
  <img src="Habits.png" alt="Habit tracker" width="48%"/>
</p>

<p align="center">
  <img src="Tasks.png" alt="Tasks board" width="48%"/>
  <img src="Analytics.png" alt="Analytics dashboard" width="48%"/>
</p>

## Live Demo

🔗 Demo: https://habitos-1.onrender.com

---

## 🚧 Project Status

✅ Active Development  
🚀 New features and improvements ongoing

## Features

- **Habit Tracker** — Daily habits with streaks, completion rates & calendar heatmap
- **Tasks** — Drag-and-drop task management with saved links and file attachments (To do / Started / In progress / Done)
- **Analytics** — Charts for weekly/monthly habit activity and task completions
- **Profile Page** — Stats overview and account settings

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Flask (Python 3.10+) |
| Database | MongoDB Atlas + PyMongo |
| Auth | bcrypt + Flask Sessions |
| Frontend | HTML5, CSS3, Vanilla JS |
| Charts | Chart.js |

## Setup

### 1. Clone & Install

```bash
git clone <repo-url>
cd HabitOS
pip install -r requirements.txt
```

### 2. Configure Environment

Set environment variables on the host or create a private `.env.local` for local development:

```env
MONGO_URI=mongodb+srv://<user>:<pass>@cluster0.xxxxx.mongodb.net/habitos?retryWrites=true&w=majority
SECRET_KEY=your-super-secret-key
FLASK_ENV=development
FLASK_DEBUG=1
```

**MongoDB Atlas setup:**
1. Go to [mongodb.com/cloud/atlas](https://mongodb.com/cloud/atlas) and create a free cluster
2. Create a database user
3. Whitelist your IP (or use `0.0.0.0/0` for dev)
4. Copy the connection string into `MONGO_URI`

### 3. Run

```bash
python app.py
```

Visit `http://localhost:5000`

## Project Structure

```
HabitOS/
├── app.py                  # App factory
├── requirements.txt
├── .env                    # Environment config
├── routes/                 # Flask blueprints
│   ├── auth_routes.py
│   ├── dashboard_routes.py
│   ├── habit_routes.py
│   ├── task_routes.py
│   ├── analytics_routes.py
│   └── profile_routes.py
├── models/                 # MongoDB document schemas
├── utils/                  # DB, auth, analytics helpers
├── templates/              # Jinja2 HTML templates
└── static/                 # CSS & JS assets
```

## MongoDB Collections

| Collection | Purpose |
|-----------|---------|
| `users` | Account data |
| `habits` | Habit definitions + completion dates |
| `tasks` | Kanban tasks |

## API Endpoints

| Method | Route | Description |
|--------|-------|-------------|
| POST | `/habits/complete/<id>` | Toggle today's completion |
| POST | `/tasks/add` | Add new task (JSON) |
| POST | `/tasks/update/<id>` | Update task status (drag-drop) |
| GET | `/analytics/data` | Analytics data JSON |

## Bundle checkout

See [merchant setup](BUNDLE.md) for Razorpay, PayPal and private PDF delivery.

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

Run auth regression checks without production credentials:
`python -m pip install -r requirements-dev.txt` then
`python -m unittest discover -s tests -v`. These use a mock database/provider and
cover verified/unverified access, existing data retention, migration, reset/retry,
CSRF, rate limits and provider outages. A real inbox verification remains a deployment
acceptance check.

## License

MIT (as stated in the original README). This repository does not currently include a separate license file.
