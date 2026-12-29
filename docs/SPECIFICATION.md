# SmartCity: Specification

**Version 1.2, 29 December 2026.** Replaces 1.1, after a full review of the finished app. It adds what to do when an officer leaves or an assignment fails, and lets an admin choose which department handles a category. It also removes mentions of the Django admin site, which the app does not use. Any change needs Harsh's approval and a new version number.
Related: [ML plan](ML_PLAN.md), [deployment](DEPLOYMENT.md).

## 1. Purpose

A web app where citizens report civic problems, admins verify and assign them, and officers fix them and upload proof. A machine learning model estimates how long a complaint will take from submission, and flags those likely to be unusually slow.

This is a solo project. It should show full-stack development, backend engineering, database design, ML evaluation and a tested production image.

**Not in version 1:** LLMs or chatbots, native mobile apps, microservices, Kubernetes, real-time officer tracking, computer vision.

## 2. Roles

| Role | Can do |
|---|---|
| Citizen | Register, report, track own complaints |
| Officer | See complaints currently assigned to them, add notes, submit proof |
| Admin | Verify, reject, set priority, assign, reassign, approve or return proof, manage officers, departments and which department handles each category, view the dashboard |

Public sign-up always creates a citizen, whatever role the request asks for. Admins create officer accounts. The first admin is created from the command line.

## 3. Features

**Must have**
- Accounts, login, password reset, role permissions
- Report with category, sub-type, map pin and up to 3 photos
- Tracking with a timeline
- Admin queue, verification, assignment, reassignment
- Automatic assignment with a priority queue for each department
- Officer work list, notes and proof
- Proof approval or return
- Deadlines and overdue flags
- Time estimate and delay risk, shown to admins only
- Basic admin dashboard: open, overdue, by category, by risk, median resolution time

**After version 1, one at a time**
- Citizen rating (1 to 5) with comment
- In-app notifications
- Nearby-complaint warning: same category, still open, within 100 m. It uses category and distance only, and never blocks a report

**Later:** email notifications, public map, complaint forecasting, other languages, escalations.

## 4. Workflow

| From | To | Who | Required |
|---|---|---|---|
| (new) | SUBMITTED | Citizen | Valid report |
| SUBMITTED | UNDER_REVIEW | Admin | None |
| UNDER_REVIEW | VERIFIED | Admin | Priority |
| UNDER_REVIEW | REJECTED | Admin | Reason |
| VERIFIED | ASSIGNED | The app, or an admin by hand | Active officer in the right department |
| ASSIGNED | IN_PROGRESS | Assigned officer | None |
| ASSIGNED or IN_PROGRESS | VERIFIED | Admin, by deactivating the officer | See "When an officer leaves" |
| IN_PROGRESS | RESOLUTION_SUBMITTED | Assigned officer | Summary and at least one photo |
| RESOLUTION_SUBMITTED | IN_PROGRESS | Admin | Remarks |
| RESOLUTION_SUBMITTED | RESOLVED | Admin | None |

Any other change is refused. REJECTED and RESOLVED are final.

Reassigning is a separate action, allowed in ASSIGNED or IN_PROGRESS. It returns the complaint to ASSIGNED, and the previous officer loses access at once.

### Automatic assignment

Each category belongs to one department. An admin can give it to another active department: waiting and new complaints follow, and work that an officer already has stays with them. When a complaint is verified, the app gives it to an active officer of that department.

- **Who:** the officer with the fewest active complaints. In a tie, the one who has gone longest without new work. Active means ASSIGNED or IN_PROGRESS; a complaint with proof submitted does not count.
- **Limit:** 3 active complaints for each officer.
- **Critical and High** never wait for a free place. If everyone is at the limit, they go to the officer with the least work, and the history says so.
- **Medium and Low** wait in the department's queue. They stay VERIFIED, so no deadline is running yet.

**Queue order**
1. Critical, then High. They wait only when the department has no active officer
2. Complaints that have waited since verification longer than their own time limit (Medium 5 days, Low 10 days)
3. Medium, then Low

Within each group, the longest wait goes first. Group 2 prevents starvation: without it, a Low complaint could wait forever while Medium ones keep arriving.

**When the queue is checked:** after a complaint is verified, reassigned or changes priority, after proof is submitted, when an officer is added, moved, deactivated or reactivated, and when a category changes department. There is no background job.

**The app never** moves a complaint that an officer already has, mixes demo and real work, or uses the prediction model to choose. An admin can still assign or reassign by hand, even above the limit.

**If an automatic assignment fails**, the action before it stays saved and the error goes to the server log. The complaint is still VERIFIED, so it keeps its place in the queue. It is tried again at the next change in the department, when an admin presses "Assign now" on the dashboard, when the app starts, and when `manage.py fill_queues` is run. An admin can also assign it by hand. Trying again never assigns a complaint twice.

Admins see the queue, each complaint's place in it and each officer's work. Citizens and officers do not. Officers see roles in the timeline, not the names of citizens or colleagues.

### When an officer leaves

An inactive officer cannot log in, so their complaints would be stuck. The app therefore refuses to deactivate an officer with open complaints, unless the admin hands them over in the same step. Their assignments then end, the complaints return to VERIFIED with a history entry, and the queue gives them to colleagues. Deadlines do not change. Proof that waits for approval must be approved or returned first. An officer with open complaints cannot change department.

## 5. Time rules

### Stored times

| Field | Set when | Can it change? |
|---|---|---|
| `reported_at` | Citizen submits | Never |
| `assigned_at` | **First** assignment | Never, even on reassignment |
| `deadline_at` | First assignment: `assigned_at` + priority limit | Only if an admin changes the priority |
| `resolved_at` | Admin approves the proof | Never |

Limits: Critical 1 day, High 2 days, Medium 5 days, Low 10 days. These are calendar days, stored in UTC and shown in India time.

Each assignment record keeps its own start and end, so reassignment history is not lost. If an admin changes priority after assignment, the deadline is recalculated from the original `assigned_at`, and the change is recorded. Returning proof does not reset the deadline. Priority cannot change once a complaint is resolved or rejected.

### Four separate values on screen

All four appear for admins. Citizens and officers see elapsed time and the official deadline, but not the estimate or risk.

| Value | Meaning | Before assignment |
|---|---|---|
| Estimated resolution time | Model output, total days from `reported_at`; "60+ days" at the model's limit | Shown |
| Elapsed time | Now (or `resolved_at`) minus `reported_at` | Shown |
| Remaining deadline time | `deadline_at` minus now; negative means overdue | "Not assigned yet" |
| Predicted delay risk | Chance of being unusually slow for its category | Shown |

**The estimate and the deadline use different clocks.** One starts at submission, the other at assignment. The interface must label both, and must not call delay risk "chance of missing the deadline", because the model does not predict that.

The app may show one plain calculation: whether `reported_at` + estimate falls after `deadline_at`. It is labelled as a comparison, not a prediction.

**The model never changes a priority or a deadline.** The prediction code has no write access path to either field, and a test checks this.

Overdue is calculated when a page is loaded, so no background job is needed.

## 6. Architecture

```
Browser (React build)
      | same site, session cookie + CSRF token
Django app: REST API, permissions, workflow, prediction, serves React
      |                    |                      |
PostgreSQL service    Private photo storage    Model file (read-only)

Offline: NYC 311 -> training scripts -> model file + metrics report
```

| Part | Choice |
|---|---|
| Backend | Python 3.12, Django, Django REST Framework |
| Database | PostgreSQL |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Recharts |
| Map | Leaflet with OpenStreetMap |
| ML | pandas, scikit-learn, XGBoost |
| Tests | pytest, GitHub Actions |
| Deployment | One Docker image |

**Login:** Django sessions in secure, HttpOnly cookies. React and the API share one address, so JWTs would add risk without a benefit.

**No PostGIS:** the 100 m check uses a small latitude/longitude box and a distance formula.

## 7. Data model

| Table | Main fields | Key rules |
|---|---|---|
| User | email, name, role, department, is_active | Unique email; an officer must have a department |
| Department | name, is_active | Unique name. Closing it needs no active officers and no categories |
| Category | code, name, department | Each category belongs to one department |
| SubType | category, code, name, nyc_descriptor | `nyc_descriptor` empty means no estimate |
| Complaint | number, title, description, category, sub-type, latitude, longitude, address, status, priority, citizen, the four times | Priority empty until verified; deadline exists only with `assigned_at` |
| ComplaintPhoto | complaint, uploaded_by, kind, file key, size, submission round | Kinds: REPORT, PROGRESS, PROOF |
| Assignment | complaint, officer, assigned_by, started_at, ended_at | **Only one open assignment per complaint** (partial unique constraint); `assigned_by` empty means the app |
| StatusHistory | complaint, actor, action, old and new status, note, created_at | Add only; `actor` empty means the app |
| StaffChange | admin, note, created_at | Add only. What admins did to officers, departments and categories |
| Prediction | complaint, estimated days, risk probability, risk level, inputs used, model version, created_at | Add only; the original is never overwritten |
| Feedback | complaint, rating, comment | After version 1. One per complaint; 1 to 5 |
| Notification | recipient, complaint, message, read_at | After version 1 |

Records with history are deactivated, not deleted. Foreign keys use `PROTECT`.

## 8. Backend integrity

1. **Transitions:** one service module owns the table in section 4. Views never set a status directly. The Django admin site is not installed. Tests cover every status pair, including all the invalid ones.
2. **History:** the model refuses update and delete, including bulk operations. History is written in the same transaction as the change. A person with direct database access could still alter it, so we claim "append-only through the application", not "tamper-proof".
3. **Assignment:** in one transaction, lock the complaint row, re-check its status, lock the officer, check they are active and in the right department, then save the assignment, times, status and history. If any step fails, none are saved.
4. **Two admins at once:** the second request waits for the lock, finds the complaint already assigned, and gets a 409 error. The database constraint is a second guard. This is tested with two real PostgreSQL connections; SQLite cannot prove it.
5. **Two automatic assignments at once:** the department row is locked first, then the waiting complaints, then the officers. The work of each officer is counted after the locks, so two complaints cannot both take the last free place. The queue is a sorted database query, so it survives restarts.
6. **Staff changes:** these lock the departments first, in the same order as automatic assignment. So an officer cannot be given work while leaving, and a department cannot gain an officer while closing.
7. **Permissions:** checked on the server for every request. Each role's queries return only the records it may see, and anything else returns 404. Hiding a button in React is not a security control.

### Photo visibility

| Photo | Owner citizen | Assigned officer | Admin | Anyone else |
|---|---|---|---|---|
| Report | Yes | Yes | Yes | No |
| Progress | No | Yes | Yes | No |
| Proof, before approval | No | Yes | Yes | No |
| Proof, approved round | Yes | Yes | Yes | No |

### Uploads
- JPG and PNG only, 5 MB each, 3 per request, with a limit on image dimensions
- Checked by decoding the image, not by file name or declared type
- Re-encoded before saving, which removes location data and hidden content
- Random file names, stored privately, sent only through a permission-checked address
- If the database save fails, uploaded files are removed

### Other protection
- Limits on failed logins, sign-ups, password resets and reports. All but reports count by network address, signed in or not, and are kept in PostgreSQL so every server process shares them. `X-Forwarded-For` is used only when `TRUSTED_PROXIES` is set
- Password links last a day, work once, and carry the token after `#`, which browsers never send to a server. Asking for a reset gives the same answer, just as fast, whether or not the account exists
- CSRF checks, Django password rules, secure cookies and HTTPS in production, a Content Security Policy that allows only this site's scripts, and no secrets in the repository

**Accepted:** the sign-up form says when an email is already registered. Hiding that needs email confirmation, which version 1 does not have.

## 9. Admin prediction panel

| Shown | Source |
|---|---|
| Estimated resolution time | Model, in days from submission, or "60+ days" |
| Official deadline | `deadline_at`, or "Starts at assignment" |
| Delay risk | Low, Medium or High, with the probability only if it is well calibrated |
| Input factors | The exact values stored with the prediction |
| Which inputs matter most | Permutation importance from the evaluation report, labelled "for the model overall, not this complaint" |
| Model version | From the model file |

A fixed note reads: "Trained on New York City data. Not validated for Ahmedabad."

No written reasons are generated. If a category has no matching data, or the model file fails to load, the panel says "No estimate available", and reporting still works.

## 10. Deployment

| Need | Decision |
|---|---|
| App | One Docker image: build React, then copy it into the Django image. WhiteNoise serves it |
| Database | Separate managed PostgreSQL, never inside the app container |
| Photos | Local folder in development; private S3-compatible bucket in production, because app containers can lose their disk on redeploy |
| Secrets | Environment variables. `.env.example` has names only. The app refuses to start in production without them |
| Model file | Versioned with a checksum and included in the image; only our own files are loaded |
| Tests | GitHub Actions runs backend tests on real PostgreSQL, frontend checks, a browser test of the whole workflow and the image build |
| Email | SMTP settings for password resets and officer invitations; printed to the console in development |

The app is not on a public host. A plan for free providers is in [Deployment](DEPLOYMENT.md).

## 11. Inconsistencies found and resolved

| # | Problem | Decision |
|---|---|---|
| 1 | The draft compared a from-submission estimate with a from-assignment deadline | Different labels and definitions (section 5) |
| 2 | The Java design doc starts deadlines at verification; its code starts them at assignment | Assignment |
| 3 | "Delay risk" had no definition | At or above its category's threshold, set from training data (ML plan, section 8) |
| 4 | The draft used New York's count of open complaints as an input. That runs to thousands, while a demo city has a handful | Removed from the app's model |
| 5 | Season was an input, but New York winters say nothing about Ahmedabad's monsoon | Removed from the app's model; tested offline only |
| 6 | Some categories have no New York match | No estimate, and the app says so |
| 7 | Email was "later", but password reset needs it | SMTP for resets and officer invitations only |
| 8 | Photos on the app's own disk could vanish on redeploy | Separate bucket |
| 9 | Duplicate check used text similarity with no data to tune it | Distance and category only |
| 10 | Two active assignments were possible in theory | Lock plus database constraint |
| 11 | An NYC "closed" date is not the same as an admin-approved fix | Stated in the app and report |
| 12 | The draft training period ended one day too late for a 60-day gap | Training ends 30 December 2024 |
| 13 | "Longer than 60 days" could never be true for values capped at 60 | "Equal to or more than" |
| 14 | Ratings were listed as a citizen feature but planned for after version 1 | After version 1 everywhere |
