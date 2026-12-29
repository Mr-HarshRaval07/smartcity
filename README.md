# SmartCity

A civic complaint platform. Citizens report problems such as potholes and broken streetlights, admins assign them, and officers upload proof of the fix. A model trained on public data estimates how long each complaint may take and flags likely delays.

Not deployed publicly yet.

![Admin dashboard with demo data](docs/screenshots/dashboard.jpg)

![Complaint page with the prediction panel](docs/screenshots/prediction.jpg)

The screenshots show invented demo data.

## Features

**Citizens** report a problem with a category, a map pin and up to three photos, then follow it on a timeline.

**Admins** verify or reject reports, set a priority, reassign officers, approve or return proof, and manage staff. A dashboard shows open, overdue and resolved complaints, the median time to resolve, the waiting queue and each officer's work.

**Officers** see only the complaints assigned to them, add notes, and submit photo proof.

**Automatic assignment** gives a verified complaint to the officer in the right department with the least work. An officer takes up to 3 at once. After that, High and Critical complaints are still assigned, while Medium and Low ones wait in a priority queue. A complaint that has waited too long moves ahead, so none is forgotten.

**Rules the server enforces**
- Every status change goes through one table of allowed steps, and is saved together with its history entry
- Two admins cannot assign the same complaint at once: the row is locked, and a database constraint backs it up
- Two complaints cannot both take an officer's last free place
- Deadlines start at the first assignment and survive reassignment
- Each role gets only the records it may see; anything else returns 404
- Photos are decoded, re-encoded and stored privately, which removes location data
- History can only be added to through the app
- Repeated failed logins are blocked for 15 minutes

## Delay prediction

Trained on 301,423 New York City 311 complaints from 2024, chosen on 107,274 from spring 2025, and scored once on 93,643 from autumn 2025. Unresolved complaints are kept, not dropped.

| Task | Chosen model | Test result | Compared with |
|---|---|---|---|
| Time estimate | Median for each sub-type | Mean error 5.54 days (times capped at 60) | 5.75 for the category median, 5.54 for Random Forest |
| Delay risk | XGBoost | PR-AUC 0.324 | 0.190 for the category baseline, 0.187 for random guessing |

Machine learning did not beat a simple median for the estimate, so the app uses the median. It did help rank which complaints will be slow. Delay risk is modest: on the test set, 46% of the complaints marked High were really delayed.

**The model has not been validated for Ahmedabad or any other city.** Only admins see it, and it never changes a priority or a deadline. See the [evaluation report](ml/reports/report.md) and [model card](ml/reports/model_card.md).

## Architecture

```
React + TypeScript + Tailwind CSS  ->  Django REST API  ->  PostgreSQL
                                              |
                                    private photo storage

Offline: NYC 311 data -> training scripts -> model file read by Django
```

| Folder | Contents |
|---|---|
| `backend/accounts/` | Users, roles, departments, sign-in |
| `backend/complaints/` | Complaints, photos, workflow rules, history |
| `backend/predictions/` | Model file, estimates, admin panel data |
| `backend/dashboard/` | Dashboard numbers |
| `backend/tests/` | Backend tests |
| `frontend/src/` | React application and tests |
| `ml/` | Download, training, evaluation and reports |
| `docs/` | Design documents |

The model has only 4,872 possible inputs, so training saves its answer for each one in a small file. The web app needs no machine learning library.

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

### 5. Add demo data (optional)

Set `DEMO_PASSWORD` in `.env`, then run this from `backend`:

```powershell
.venv\Scripts\python manage.py seed_demo
```

It creates labelled demo complaints and a demo citizen, admin and officers. Demo accounts see only demo data and cannot manage staff. Running it again replaces the demo complaints and leaves real ones alone.

## Train the model

The trained model is already included. To repeat the results, from `ml`:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python download.py
.venv\Scripts\python run.py
```

The download is about 73 MB. New York updates its records, so a later download can differ slightly from the one reported here.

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

From `ml`: `.venv\Scripts\python -m pytest`

GitHub Actions runs these checks on every push, using a real PostgreSQL database. It also builds the production image and takes one complaint from report to resolved inside it, replaces the container, and restores a database backup.

## Deployment

The `Dockerfile` builds one image that serves React and the API. It needs a separate PostgreSQL database, a private S3-compatible bucket and an SMTP account. Set the names listed in `.env.example`, with `DEBUG` blank and `TRUSTED_PROXIES` set to `1` behind a host that handles HTTPS. The container updates the database when it starts. Health check address: `/api/health/`.

## Documentation

- [Specification](docs/SPECIFICATION.md): features, workflow, data model and security
- [ML plan](docs/ML_PLAN.md): data, method and evaluation
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md): phases and acceptance checks
