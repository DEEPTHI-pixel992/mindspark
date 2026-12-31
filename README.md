# MindSpark — AI Study Assistant

A free, full-stack AI study assistant built with **Flask** and **Google Gemini**.
Students can ask doubts (by text, photo or link), generate practice quizzes, and
export their study material — all behind a secure login with email-based
password reset.

**Live demo:** https://mindspark-c8s2.onrender.com

> Note: the live demo runs on Render's free tier, so the first request after a
> period of inactivity may take up to ~50 seconds to wake up.

## Features

- **Ask a Doubt chat tutor** — conversational answers powered by Google Gemini.
  - Send a **photo** of a problem (PNG / JPG / WEBP / GIF, up to 16 MB).
  - Paste a **link** and the page text is fetched and used as context.
- **Quiz generator** — creates multiple-choice quizzes on any topic, with a
  chosen difficulty and number of questions.
  - Instant grading with a score, percentage and letter grade.
  - Per-question explanations and a full result view.
- **Accounts & security**
  - Register / login / logout with hashed passwords (`werkzeug`).
  - Session management via `Flask-Login`.
  - **Forgot password** flow: a one-time 6-digit code is emailed to the user,
    with an expiry, to set a new password.
- **Export** any chat or quiz to **PDF**, **Word (.docx)** or **Excel (.xlsx)**.
- **History** — every chat and quiz is saved per user.

## Tech stack

| Layer     | Technology |
|-----------|------------|
| Backend   | Python 3.11, Flask 3, Flask-Login, Flask-SQLAlchemy |
| AI        | Google Gemini API (`google-genai`, free tier) |
| Database  | SQLite (local) / PostgreSQL (production) |
| Export    | ReportLab (PDF), python-docx (Word), openpyxl (Excel) |
| Scraping  | requests + BeautifulSoup4 (link context) |
| Frontend  | Jinja2 templates, vanilla CSS & JavaScript |
| Server    | Gunicorn |
| Hosting   | Render (free tier) + Render PostgreSQL |

## Project structure

```
mindspark-v2/
├── app.py            # App factory, config wiring and all routes
├── ai.py             # Gemini integration: tutor replies, quiz generation, link fetch
├── models.py         # SQLAlchemy models (User, PasswordReset, Chat, Message, Quiz, QuizQuestion)
├── exporters.py      # PDF / Word / Excel export builders
├── config.py         # Env-driven configuration
├── extensions.py     # Shared db / login_manager objects
├── requirements.txt  # Dependencies
├── render.yaml       # Render Blueprint (web service + PostgreSQL)
├── templates/        # Jinja2 HTML templates
└── static/           # CSS and JavaScript
```

## Getting started (local)

```powershell
# 1. Clone
git clone https://github.com/DEEPTHI-pixel992/mindspark.git
cd mindspark

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
copy .env.example .env        # then edit .env

# 5. Run
python app.py
```

Open http://127.0.0.1:5000 . The database tables are created automatically on
first run (`db.create_all()`), and with an empty `DATABASE_URL` the app uses a
local SQLite file at `instance/app.db`.

## Environment variables

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Flask session secret (use a long random value) |
| `APP_NAME` | Name shown in the UI (default `MindSpark`) |
| `DATABASE_URL` | Postgres connection string. Empty → local SQLite |
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Gemini model name (default `gemini-3.5-flash-lite`) |
| `MAIL_SERVER` | SMTP server (default `smtp.gmail.com`) |
| `MAIL_PORT` | SMTP port (default `587`) |
| `MAIL_USERNAME` | Email address used to send reset codes |
| `MAIL_PASSWORD` | Email **app password** (not your normal password) |
| `MAIL_USE_TLS` | Use STARTTLS (default `true`) |

For Gmail you must enable 2-Step Verification and generate an
[App Password](https://myaccount.google.com/apppasswords) to use as
`MAIL_PASSWORD`.

## Deployment (Render)

This repo ships a [`render.yaml`](render.yaml) Blueprint that creates both the
web service and a free PostgreSQL database.

1. Push this repo to GitHub.
2. In Render: **New +** → **Blueprint** → select this repo.
3. Render reads `render.yaml`. When prompted, fill the secret values
   (`GEMINI_API_KEY`, `MAIL_USERNAME`, `MAIL_PASSWORD`) — they are marked
   `sync: false` so they stay out of git.
4. Deploy. The start command is:
   `gunicorn app:app --bind 0.0.0.0:$PORT`

## Author

**Deepthi** — [github.com/DEEPTHI-pixel992](https://github.com/DEEPTHI-pixel992)

Built as a learning project to explore full-stack web development and the
Google Gemini API.
