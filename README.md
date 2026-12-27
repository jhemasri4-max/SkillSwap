# SkillSwap

SkillSwap is a full-stack reciprocal skill exchange platform for learners and teachers. It helps users share skills, find suitable matches, create learning goals, schedule sessions, exchange resources, and track progress.

## Problem Statement

Students often need help learning practical skills but may not have a formal mentor or the budget for paid courses. At the same time, other students have useful skills that they can teach. SkillSwap provides a structured platform where users can exchange knowledge based on mutual interests and availability.

## Objectives

- Connect learners with suitable teachers.
- Support reciprocal and individual skill exchange.
- Organize learning goals, group learning, sessions, reviews, and resources.
- Provide progress tracking and basic achievement features.
- Offer a simple and secure user experience.

## Key Features

- User registration and login with JWT authentication.
- User profiles, teaching skills, and learning skills.
- Skill matching and individual learning requests.
- Learning goals and progress tracking.
- Learning groups, posts, sessions, and attendance.
- Session scheduling and completion.
- Direct messaging and notifications.
- Learning resources and availability management.
- Assessments, reviews, ratings, and leaderboards.
- Email reminders with console or SMTP delivery.

## Technology Stack

- Frontend: React, Vite, JavaScript, CSS, Lucide icons.
- Backend: Python, FastAPI, SQLAlchemy, Pydantic.
- Database: PostgreSQL.
- Authentication: JWT and bcrypt password hashing.
- Testing: pytest and FastAPI TestClient.
- Development tools: Node.js/npm and Uvicorn.

## System Architecture

The React frontend communicates with the FastAPI backend through `/api` and `/health` endpoints. FastAPI validates requests, applies authentication, and uses SQLAlchemy to access PostgreSQL. The database stores users, skills, matches, requests, sessions, messages, learning progress, groups, resources, assessments, and notifications.

## Project Folder Structure

```text
skill-exchange-platform/
├── backend/
│   ├── app/
│   │   ├── models/
│   │   ├── routers/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── config.py
│   │   ├── database.py
│   │   └── main.py
│   ├── scripts/
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── layouts/
│   │   ├── pages/
│   │   └── services/
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
├── database/
│   ├── schema.sql
│   ├── additive_migration.sql
│   └── seed.sql
├── docs/
├── .gitignore
└── README.md
```

## Prerequisites

- Python 3.10 or newer.
- PostgreSQL 13 or newer.
- Node.js 18 or newer and npm.
- Windows PowerShell or a compatible terminal.

## Environment Configuration

Create `backend/.env` from `backend/.env.example`. Do not commit this file.

Required backend variables include:

- `DATABASE_URL`: PostgreSQL connection URL.
- `SECRET_KEY`: A long random value used for JWT signing.
- `ALGORITHM`: JWT signing algorithm, usually `HS256`.
- `ACCESS_TOKEN_EXPIRE_MINUTES`: Token lifetime in minutes.
- `CORS_ORIGINS`: Comma-separated allowed frontend origins.
- `EMAIL_BACKEND`: Use `console` for local testing or `smtp` for real email.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, and `SMTP_USE_TLS`: SMTP settings.

Create `frontend/.env` from `frontend/.env.example` if the backend runs at a URL other than the default local address.

Generate a local JWT secret with PowerShell:

```powershell
[Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Minimum 0 -Maximum 256 }))
```

## Database Setup

Create a PostgreSQL database and user, then use the SQL files:

```powershell
psql -U postgres -c "CREATE DATABASE skill_exchange_db;"
psql -d skill_exchange_db -f ".\database\schema.sql"
psql -d skill_exchange_db -f ".\database\additive_migration.sql"
psql -d skill_exchange_db -f ".\database\seed.sql"
```

Update `DATABASE_URL` in `backend/.env` to match the PostgreSQL credentials.

## Backend Setup

```powershell
cd ".\backend"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Edit `.env` before starting the backend.

## Automated Session Reminder Emails

Automated reminder emails use the GitHub Actions workflow in `.github/workflows/session-reminders.yml`. It checks for sessions every 30 minutes, so reminders are sent within roughly the hour before a session; scheduled runs can be delayed by GitHub.

To enable delivery:

1. Configure an SMTP email provider and verify the sender address.
2. In the GitHub repository, open **Settings → Secrets and variables → Actions**.
3. Add repository secrets named `DATABASE_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL`.
4. Open **Actions → Send session reminder emails** and run the workflow manually once to test it.

The database URL and SMTP credentials are stored as GitHub Actions secrets, not in the repository. Registration does not send welcome or verification emails.

## Frontend Setup

Open a second terminal:

```powershell
cd ".\frontend"
npm install
Copy-Item .env.example .env
npm run dev
```

Open the URL displayed by Vite, usually `http://localhost:5173`.

## How to Run Locally

1. Start PostgreSQL.
2. Configure `backend/.env`.
3. Start the backend with Uvicorn.
4. Configure `frontend/.env` if needed.
5. Start the frontend with Vite.
6. Open the frontend URL and register or log in.

The backend health endpoint is available at `http://127.0.0.1:8000/health`.

## How to Run Tests

From the project root:

```powershell
cd ".\backend"
.\.venv\Scripts\Activate.ps1
pytest -v
```

Compile backend Python files:

```powershell
python -m compileall app scripts tests
```

Build the frontend:

```powershell
cd ".\frontend"
npm run build
```

## Current Limitations

- PostgreSQL must be running and configured manually.
- Email delivery depends on valid SMTP credentials.
- Real-time communication is not implemented with WebSockets.
- Media uploads are limited by the current profile and resource implementation.
- The frontend and backend are intended for local or small-scale deployment.

## Future Enhancements

- Add real-time chat and notifications.
- Add advanced recommendation and search features.
- Add cloud database and file storage.
- Add role-based administration.
- Add automated CI/CD deployment.
- Add mobile-responsive or native applications.
