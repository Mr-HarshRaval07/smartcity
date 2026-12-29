# SmartCity

A civic complaint platform. Citizens report problems such as potholes and broken streetlights, admins assign them, and officers upload proof of the fix. A machine learning model will estimate how long each complaint takes and flag likely delays.

## Status

| Phase | State |
|---|---|
| 1. Foundation | Built |
| 2. Accounts and permissions | Built |
| 3. Reporting | Built |
| 4. Workflow | Built |
| 5. Model training | Not started |
| 6. Predictions in the app | Not started |
| 7. Dashboard | Not started |
| 8. Deployment | Not started |

## Features so far

- Sign-up, login, logout and password reset by email
- Three roles: citizen, officer and admin. Public sign-up always creates a citizen
- Admins manage departments and officer accounts. A new officer gets a link to choose a password
- Citizens report a problem with a category, a map pin and up to three photos, and follow it on a timeline
- Photos are decoded, re-encoded and stored privately, which removes location data
- Admins verify, reject, prioritise, assign and reassign. Officers add notes and submit photo proof, which an admin approves or returns
- Deadlines start at the first assignment, and overdue complaints are flagged
- Every change is recorded in a history that the app can only add to
- Two admins cannot assign the same complaint at once: the row is locked, and a database constraint backs it up
- Repeated failed logins are blocked for 15 minutes
- Every API address is private unless it is explicitly made public

## Architecture

One Django application with a React frontend.

```
React + TypeScript  ->  Django REST API  ->  PostgreSQL
```

| Folder | Contents |
|---|---|
| `backend/config/` | Settings, URLs, health check |
| `backend/accounts/` | Users, roles, departments, sign-in |
| `backend/complaints/` | Complaints, photos, workflow rules, history |
| `backend/tests/` | Backend tests |
| `frontend/src/` | React application and tests |
| `docs/` | Design documents |

## Setup

You need Python 3.12, Node.js 24 and PostgreSQL 18. Commands are for Windows PowerShell and start from the project folder.

### 1. Create the database

```powershell
psql -U postgres
```

At the `postgres=#` prompt, run these lines. `\password` asks for a new password without showing it.

```
CREATE ROLE smartcity LOGIN CREATEDB;
\password smartcity
CREATE DATABASE smartcity OWNER smartcity;
\q
```

`CREATEDB` lets the tests create their own temporary database.

### 2. Add your settings

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Open `.env` and fill in:

| Name | Value |
|---|---|
| `SECRET_KEY` | The text printed by the second command |
| `DEBUG` | `true` |
| `DB_NAME` | `smartcity` |
| `DB_USER` | `smartcity` |
| `DB_PASSWORD` | The password you chose, in single quotes |

Leave the rest blank. Git ignores `.env`.

### 3. Start the backend

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py createsuperuser
.venv\Scripts\python manage.py runserver
```

`createsuperuser` makes the first admin. In development, emails such as password reset links are printed in this terminal.

### 4. Start the frontend

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 and log in as the admin, or create a citizen account.

## Tests

Backend, from `backend`:

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

Frontend, from `frontend`:

```powershell
npm run lint
npm test
npm run build
```

GitHub Actions runs these checks on every push, using a real PostgreSQL database.

## Documentation

- [Specification](docs/SPECIFICATION.md): features, workflow, data model and security
- [ML plan](docs/ML_PLAN.md): data, method and evaluation
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md): phases and acceptance checks
