# HabitOS 🚀

> Productivity platform for students and developers to manage habits, tasks, links and files in one place.

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/Flask-Backend-black?logo=flask"/>
  <img src="https://img.shields.io/badge/MongoDB-Atlas-47A248?logo=mongodb&logoColor=white"/>
  <img src="https://img.shields.io/badge/Status-Active_Development-success"/>
</p>

## 📑 Table of Contents

- [📸 Preview](#-preview)
- [🌐 Live Demo](#-live-demo)
- [🚀 Features](#features)
- [🛠 Tech Stack](#tech-stack)
- [⚙️ Setup](#setup)
- [📂 Project Structure](#project-structure)
- [🗄 MongoDB Collections](#mongodb-collections)
- [🔌 API Endpoints](#api-endpoints)
- [📜 License](#license)
## 📸 Preview

## 📸 Preview

<p align="center">
  <img src="Dashboard.png" width="48%"/>
  <img src="Habits.png" width="48%"/>
</p>

<p align="center">
  <img src="Tasks.png" width="48%"/>
  <img src="Analytics.png" width="48%"/>
</p>
## 🌐 Live Demo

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

## License
## 📸 Preview

### Dashboard
![Dashboard](Dashboard.png)

### Habit Tracker
![Habits](Habits.png)

### Tasks
![Tasks](Tasks.png)

### Analytics
![Analytics](Analytics.png)
MIT

## Bundle checkout

See [merchant setup](BUNDLE.md) for Razorpay, PayPal and private PDF delivery.
