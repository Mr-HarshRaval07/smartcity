# Deployment

**This is a plan. The app has not been put on these services.** GitHub Actions tests the production image with a real PostgreSQL database and a stand-in for the photo bucket. The hosts, real email and the live checks below are untested.

One free service from each of three providers. The app itself is not tied to them: it needs any host that runs a Docker image, any PostgreSQL 18, any private S3-compatible bucket and any SMTP account.

| Need | Service | Free limit, checked 29 December 2026 |
|---|---|---|
| App and HTTPS | [Render](https://render.com/docs/free), Singapore | 512 MB of memory. Sleeps after 15 minutes without visitors, then takes about a minute to wake |
| Database | [Neon](https://neon.com/docs/introduction/plans) PostgreSQL 18, Singapore | 1 GB. Can be restored to any moment in the last 6 hours |
| Photos | [Neon Object Storage](https://neon.com/docs/storage/overview), private bucket | 5 GB, one region, no second copy |
| Email | Brevo SMTP on port 2525 | A daily limit. The sender address must be verified |

Render's own free database is not used, because it is deleted after 30 days. Render's free plan also blocks the usual email port, 587.

## First deployment

1. **Neon:** create a project in Singapore with PostgreSQL 18. Copy the direct host (without `-pooler`), database name, user and password.
2. **Neon storage:** create a private bucket named `photos`, and a credential with `storage:read` and `storage:write`. Copy the endpoint, access key and secret.
3. **Brevo:** verify a sender address and create an SMTP key.
4. **Render:** choose New, then Blueprint, and pick this repository. It reads [`render.yaml`](../render.yaml) and asks for the secret values. If Render gives the site another name, correct `ALLOWED_HOSTS` and `FRONTEND_URL`.
5. Create the first admin and the demo data from your own computer, as described below.

Never put a secret in a file that Git tracks. `.env.production` is ignored.

## Commands against the live database

Free Render services have no command line, so run these from `backend` on your own computer. Put the same settings as on Render in `.env.production`, one `NAME=value` per line without quotes, with `DEBUG=false`. Two values differ: leave out `PGSSLROOTCERT` and set `DB_SSLMODE=require`. Use a new terminal and close it afterwards.

```powershell
Get-Content ..\.env.production | Where-Object { $_ -match '^\w+=' } | ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$name" $value }
```

```powershell
.venv\Scripts\python manage.py createsuperuser
```

```powershell
.venv\Scripts\python manage.py seed_demo
```

`seed_demo` needs `DEMO_PASSWORD`. Run it again at any time to put the demo back to its starting state.

## Checks after each deployment

- [ ] `/api/health/` answers `{"status": "ok", "database": "ok"}`
- [ ] The whole workflow passes: set `SITE` and `DEMO_PASSWORD`, then run `python .github/smoke_test.py full`
- [ ] After a redeploy, `python .github/smoke_test.py redeploy` still finds the complaint and its photos
- [ ] A password reset email arrives, and its link works once
- [ ] The visitor's address is read correctly. A made-up `X-Forwarded-For` header must not get around the limits, and one visitor must not use up another's. If either fails, correct `TRUSTED_PROXIES`

## Backup and recovery

Take a copy before any risky change. `pg_dump` must be version 18. After the first command above:

```powershell
$env:PGPASSWORD = $env:DB_PASSWORD; $env:PGSSLMODE = 'require'
```

```powershell
pg_dump -h $env:DB_HOST -U $env:DB_USER -d $env:DB_NAME -Fc --no-owner --no-privileges -f smartcity.dump
```

Restore into a new, empty database, compare the row counts, and only then point the app at it:

```powershell
pg_restore -h localhost -U postgres -d restored --no-owner --exit-on-error smartcity.dump
```

The dump contains personal data. Git ignores `*.dump`, but delete the file when it is no longer needed.

| Problem | What happens, and what to do |
|---|---|
| A deployment fails its health check | Render keeps the previous version running. Read the log, fix and push |
| The database is unavailable | The health check answers 503. The app recovers by itself when the database returns |
| Photo storage is unavailable | A report with photos fails and saves nothing, so it can be sent again |
| Data was damaged | Restore in Neon to an earlier moment, up to 6 hours back, or restore the last dump |
| A secret was exposed | Replace it at its provider, then on Render. A new `SECRET_KEY` logs everyone out |

**Accepted limits of the free setup:** the first visit after a quiet period is slow, photos have no second copy, and backups are made by hand. That is enough for a demonstration, not for a real city.
