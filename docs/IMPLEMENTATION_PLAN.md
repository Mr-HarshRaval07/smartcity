# SmartCity: Implementation Plan

**Version 1.1, 29 December 2026.** Replaces 1.0.1: records what is done. **Phases 1 to 7 are complete. Phase 8 is prepared, but nothing is deployed.** Any change needs Harsh's approval and a new version number.

Phases run in order, except where phase 5 says otherwise. Each ends with a review before the next begins.

## 1. Phases

### Phase 1: Foundation (small)
**Deliver:** repository, Django and React projects, PostgreSQL connection, settings from environment variables, custom user model, GitHub Actions.
**Accept when:**
- [x] A new clone runs by following the README
- [x] Backend tests run on PostgreSQL in GitHub Actions
- [x] A failing test blocks the build
- [x] No secrets are in the repository

### Phase 2: Accounts and permissions (medium)
**Deliver:** sign-up, login, logout, password reset, roles, departments, officer creation.
**Accept when:**
- [x] Sending `role=ADMIN` at sign-up still creates a citizen
- [x] Tests cover every role against every endpoint
- [x] Repeated failed logins are limited
- [x] Deactivated users lose access

### Phase 3: Reporting (medium)
**Deliver:** complaint form, categories, map pin, photos, citizen list and detail pages.
**Accept when:**
- [x] A citizen can report and view a complaint, but gets 404 for someone else's
- [x] A renamed non-image file and an oversized image are refused
- [x] Saved photos contain no location data
- [x] A failed save leaves no stray files

### Phase 4: Workflow (large)
**Deliver:** review, assignment, reassignment, officer pages, proof, approval, history, deadlines.
**Accept when:**
- [x] One complaint goes from report to resolved in the browser
- [x] Every status pair is tested, including invalid ones
- [x] Two simultaneous assignments give one success and one 409, on PostgreSQL
- [x] A failure midway through assignment saves nothing
- [x] History cannot be edited or deleted through the app
- [x] Reassignment keeps the original deadline
- [x] An admin priority change recalculates the deadline from the first assignment and is recorded
- [x] Elapsed time and remaining deadline are correct before assignment, after it, and when overdue

### Phase 5: Model training (large)
Does not depend on phases 2 to 4, so it can move earlier if needed.
**Deliver:** download script, data checks, cleaning rules, baselines, Random Forest, XGBoost, evaluation report, model card.
**Accept when:**
- [x] One command repeats the results from the saved data
- [x] A test proves unresolved complaints are kept
- [x] A test proves no outcome window reaches into the next date range
- [x] A test proves only fields allowed by the ML plan reach the model
- [x] Downloaded counts are compared with the ML plan and differences explained
- [x] A test proves a complaint recorded as 60 days counts as delayed when the threshold is 60
- [x] The report has every measure in the ML plan, for every model
- [x] The test set was used once, after the model was chosen
- [x] The outcome is accepted even if a median wins

### Phase 6: Predictions in the app (medium)
**Deliver:** estimate on submission, admin prediction panel, sorting by risk.
**Accept when:**
- [x] The panel shows the estimate, deadline, risk, inputs, overall input importance and model version
- [x] Estimate, elapsed time, remaining deadline and delay risk are shown as four separate values
- [x] Citizens and officers cannot get the estimate or risk through the API
- [x] Reporting still works with the model file missing
- [x] Unmatched categories show "No estimate available"
- [x] A test proves prediction never changes priority or deadline
- [x] The New York notice is visible

### Phase 7: Dashboard (small to medium)
**Deliver:** admin dashboard with open, overdue, by category, by risk, and median resolution time.
**Accept when:**
- [x] Every number matches a direct database query in tests
- [x] Demo data is labelled as demo data

### Added after phase 7: Automatic assignment
Approved separately. See the specification, section 4.
- [x] A verified complaint goes to the officer in the right department with the least work
- [x] Medium and Low complaints wait in a priority queue, and none waits forever
- [x] Two complaints cannot both take an officer's last free place, on PostgreSQL
- [x] A failed assignment stays visible and can be tried again without repeats
- [x] An officer's open complaints are handed over before they are deactivated

### Phase 8: Deployment (medium)
**Deliver:** Docker image, managed PostgreSQL, private photo bucket, demo accounts, README with screenshots, short video.
**Accept when:**
- [ ] The full workflow works on the public link
- [ ] Photos and data survive a redeploy on the real host
- [ ] A backup of the real database has been restored once as a test
- [x] Production security settings pass Django's deployment check
- [x] Demo accounts cannot change staff or see real complaints, and `seed_demo` resets their data

In GitHub Actions, the image already keeps its data when the container is replaced, and a backup is restored. That uses a stand-in for the photo bucket.

**Version 1 is complete here.** Ratings, notifications and the nearby warning come after, one at a time.

## 2. Keeping it realistic for one person

- **Largest risks to the schedule:** phases 4 and 5.
- **Cut first:** dashboard charts, keeping the numbers. Any other cut changes the specification and needs approval.
- **Never cut:** permission tests, the assignment lock, honest ML evaluation, deployment.
- **If the ML phase disappoints:** ship the median baseline and publish the comparison.
- **Plain screens are fine.** Polish waits until phase 8.

## 3. Prerequisites

| Item | Requirement | Needed by |
|---|---|---|
| Python 3.12 | 3.12 | Phase 1 |
| Node.js | 24 | Phase 1 |
| PostgreSQL | 18, with a project user and password | Phase 1 |
| Git, GitHub account | Required | Phase 1 |
| Docker | Reserved for deployment | Phase 8 |
| Hosting, database and photo bucket accounts | Not chosen; may need a payment card | Phase 8 |
| Email sending account | Not chosen | Phase 8 |

The project owner creates all accounts and passwords.

## 4. Technical risks

| Risk | Response |
|---|---|
| ML barely beats the median | Decision rule set in advance; report it honestly |
| NYC data changes or is slow | Save one dated copy with a checksum; download in monthly parts |
| Training is too heavy for a personal computer | Tune on a sample, then fit the final model once |
| Free hosting sleeps, limits memory or deletes files | Check limits first; keep photos and data outside the app |
| XGBoost makes the Docker image large | Measure it; drop it if another model wins |
| Library versions disagree | Pin versions; train and serve with the same ones |
| Docker needs Windows virtualisation support | Check before phase 8; GitHub Actions can build the image |
| **Cloud folder syncing** thousands of dependency files and locking them | Decided: the repository is kept outside cloud-synced folders |
| Map servers have usage rules | Show attribution and keep demo use light |
| Scope grows | Nothing new until phase 8 is accepted |

## 5. Folder structure

```
smartcity-python/
  README.md
  .env.example
  Dockerfile
  .github/workflows/ci.yml
  docs/
    SPECIFICATION.md
    ML_PLAN.md
    IMPLEMENTATION_PLAN.md
  backend/
    manage.py
    config/                  settings and addresses
    accounts/                users, roles, departments
    complaints/              reports, photos, workflow, history
    predictions/             loads the model, stores estimates
    dashboard/
    tests/
  frontend/
    src/
    e2e/                     browser tests
  ml/
    manifest.json            checksums of the data
    download.py
    prepare.py
    train.py
    evaluate.py
    reports/
    data/                    not committed
```

## 6. Decisions made

1. The repository is kept outside cloud-synced folders.
2. The 60-day window and category-based 80th-percentile delay definition are approved, and were checked against the data.
3. Text-similarity duplicate detection is removed. The later nearby warning uses category and distance only.
