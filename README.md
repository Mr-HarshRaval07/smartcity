# SmartCity

A civic complaint platform. Citizens report problems such as potholes and broken streetlights, admins assign them, and officers upload proof of the fix. It also shows admins a rough estimate of how long each complaint may take, learned from public New York City data.

There is no public site. It runs on your own computer by following [Setup](#setup), and GitHub Actions builds and tests the production Docker image.

![One complaint from report to resolved: a citizen reports it, an admin verifies it, SmartCity assigns an officer, the officer adds proof and the admin approves](docs/screenshots/demo.gif)

![Admin dashboard with demo data](docs/screenshots/dashboard.jpg)

![Complaint page with the prediction panel](docs/screenshots/prediction.jpg)

| A citizen reports a problem | An officer works on a complaint |
|---|---|
| ![Report form with a map pin](docs/screenshots/report.jpg) | ![Officer page with the next step](docs/screenshots/officer.jpg) |

All pictures show invented demo data.

## Features

**Citizens** report a problem with a category, a map pin and up to three photos, then follow it on a timeline.

**Admins** verify or reject reports, set a priority, reassign officers, approve or return proof, and manage officers, departments and which department handles each category. A dashboard shows open, overdue and resolved complaints, the median time to resolve, the waiting queue and each officer's work.

**Officers** see only the complaints assigned to them, add notes, and submit photo proof.

**Automatic assignment** gives a verified complaint to the officer in the right department with the least work. An officer takes up to 3 at once. After that, High and Critical complaints are still assigned, while Medium and Low ones wait in a priority queue. A complaint that has waited too long moves ahead, so none is forgotten. If an assignment fails, the complaint stays in the queue and can be tried again. When an officer leaves, their open complaints go back to the queue.

**Rules the server enforces**
- Every status change goes through one table of allowed steps, and is saved together with its history entry
- Two admins cannot assign the same complaint at once: the row is locked, and a database constraint backs it up
- Two complaints cannot both take an officer's last free place
- Deadlines start at the first assignment and survive reassignment
- Each role gets only the records it may see; anything else returns 404
- Photos are decoded, re-encoded and stored privately, which removes location data
- History can only be added to through the app
- Repeated failed logins are blocked for 15 minutes, and sign-ups and password resets are limited for each network address
- Password links work once, and their token never reaches a server log

## Delay prediction

Trained on 301,423 New York City 311 complaints from 2024, chosen on 107,274 from spring 2025, and scored once on 93,643 from autumn 2025. Unresolved complaints are kept, not dropped.

| Task | Used in the app | Test result | Compared with |
|---|---|---|---|
| Time estimate | Median for each sub-type | Mean error 5.54 days (times capped at 60) | 5.75 for the category median, 5.54 for Random Forest |
| Delay risk | XGBoost | PR-AUC 0.324 | 0.190 for the category share, 0.187 for random guessing |

**Machine learning added little.** It did not beat a simple median for the estimate, so the app uses the median. For delay risk, most of the gain over the category share comes from knowing the sub-type: on the validation set, a lookup table by sub-type and weekday scores 0.361 and XGBoost 0.368. The flag is also weak. On the test set, 46.4% of the complaints marked High were really delayed, and High caught only 4.5% of all delayed ones.

"Delayed" means at least as slow as the slowest fifth of its category in the training data. It does not mean missing a SmartCity deadline. Nothing here shows that the model makes repairs faster.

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
| `backend/accounts/` | Users, roles, departments, sign-in, staff changes |
| `backend/complaints/` | Complaints, photos, workflow rules, history |
| `backend/predictions/` | Model file, estimates, admin panel data |
| `backend/dashboard/` | Dashboard numbers |
| `backend/tests/` | Backend tests |
| `frontend/src/` | React application and tests |
| `frontend/e2e/` | Browser tests of the whole app |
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

The download is about 73 MB and is not in Git. [`manifest.json`](ml/manifest.json) has the checksum of every file behind the reported results. `download.py` checks each file against it, so running it again proves that your copy is the same. New York updates its records, so a later download may differ. It is then refused, unless you add `--new-data` to train on it anyway.

## Tests

Backend, from `backend`:

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

Frontend, from `frontend`:

```powershell
npm run lint
npm run typecheck
npm test
npm run build
npm run test:e2e
```

The last command drives the real app in Chrome, with Django and its own empty database named after yours with `_e2e` added. It needs the build, the backend `.venv` and Google Chrome.

From `ml`: `.venv\Scripts\python -m pytest`

GitHub Actions runs these checks on every push, using a real PostgreSQL database. It also runs the browser test, builds the production image and takes one complaint from report to resolved inside it, replaces the container, and restores a database backup.

## Deployment

The `Dockerfile` builds one image that serves React and the API. It needs a separate PostgreSQL database, a private S3-compatible bucket and an SMTP account. The container updates the database when it starts.

It has not been put on a public host. [Deployment](docs/DEPLOYMENT.md) has a plan for doing so with free services: their limits, every step, and backup and recovery. Two settings need care on any host:

- **`TRUSTED_PROXIES`:** the number of proxies in front of the app. They must add the visitor's address to `X-Forwarded-For`, and nobody may reach the container around them. Otherwise the limits can be avoided
- **`DB_SSLMODE`:** `verify-full` when the database is on another computer, or at least `require`

## Documentation

- [Specification](docs/SPECIFICATION.md): features, workflow, data model and security
- [ML plan](docs/ML_PLAN.md): data, method and evaluation
- [Deployment](docs/DEPLOYMENT.md): hosting, checks, backup and recovery

## Licence

The code is under the [MIT licence](LICENSE). The New York City data is not included. Map pictures are © OpenStreetMap contributors.

Built with an AI coding assistant (Claude). Idea, requirements and decisions by Harsh Raval.
