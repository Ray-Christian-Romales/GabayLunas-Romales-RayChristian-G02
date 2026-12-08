# GabayLunas

A smart symptom guide, OTC medicine guide, and Cebu hospital directory.
Django 6.1 web app for Information Management 2 (CIT-U, Section G02) by Ray Christian C. Romales.

> GabayLunas provides first-aid informational guidance only and is not a substitute for professional clinical medical advice.

## Deployment

- **Live site:** https://gabaylunas.onrender.com
- **Repository:** https://github.com/Ray-Christian-Romales/GabayLunas-Romales-RayChristian-G02
- **Final SDD:** `docs/GabayLunas-Romales-RayChristian-G02-SDD.pdf`

The site runs on Render's free tier, which sleeps when idle. The first request after a quiet period can take about a minute.

## Test accounts (test passwords only)

| Role | Email | Password |
|---|---|---|
| Citizen User | citizen1@example.com | GabayDemo-2026! |
| Medical Reviewer | reviewer1@example.com | GabayDemo-2026! |
| Medical Reviewer | reviewer2@example.com | GabayDemo-2026! |

Use both reviewers to demonstrate the verification workflow: one submits an entry, the other approves or rejects it (a reviewer cannot approve their own entry).

## Features

- **Accounts and roles:** email registration (always creates a Citizen), email login/logout, role-based dashboards (`@role_required`), own-profile view and edit (name, contact number, city, blood type, allergies).
- **Gabay (symptom guide):** symptoms grouped by body part, weighted ranking of up to five APPROVED illnesses, verified dietary Do's and Don'ts, redirect-after-POST results page, and saved search history (view, delete one, clear all).
- **Red-flag alerts:** URGENT banner with ER-capable facilities (profile city first) and the primary emergency contact with `tel:` links, OTC medicines hidden for that search; ADVISORY notice for moderate illnesses; medical disclaimer on login, register, results and medicine pages.
- **Lunas (OTC medicines):** searchable APPROVED and OTC-only medicines with a three-layer Rx block (form question, model `clean()`, database `CHECK (is_otc = TRUE)`).
- **Facility directory:** public `/facilities/` page filterable by city, barangay, type and ER, ER facilities first, click-to-call.
- **Personal tools:** up to 3 emergency contacts with automatic primary swap and promotion; bookmarks for facilities, medicines and illnesses (exactly one item per bookmark, no duplicates).
- **Reviewer console:** CRUD for symptoms, illnesses (inline symptom weights), dietary guidelines, medicines (illness links) and facilities, plus one verification queue (PENDING, APPROVED, REJECTED with required notes, reviewer segregation, `transaction.atomic()`).
- **Interface:** one clinical design system with a light/dark toggle, split-screen login and register, responsive navbar with a mobile drawer, custom `404.html` and standalone `500.html`.

## Tech stack

| Layer | Choice |
|---|---|
| Runtime | Python 3.15 (`.python-version`), Django 6.1.3 |
| Server | Gunicorn 27.0.1 (`gunicorn gabaylunas.wsgi:application`) |
| Database | Supabase PostgreSQL (Session pooler, port 5432, `sslmode=require`), psycopg 3.3.9 |
| Static files | WhiteNoise 6.12.0 (`CompressedManifestStaticFilesStorage`) |
| Configuration | django-environ 0.14.0 |
| Hosting | Render Web Service (Singapore, Free), deployed from `main` |

## Configuration (environment variables)

`DJANGO_*` names win; the plain names (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`) are accepted as fallbacks. See `.env.example`.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required when debug is off; a placeholder value stops startup |
| `DATABASE_URL` | PostgreSQL URL (Supabase Session pooler). Required in production |
| `DJANGO_DEBUG` | Defaults to `False`. Use `True` only for local development |
| `DJANGO_ALLOWED_HOSTS` | Comma list or `*`; the Render host is added automatically |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | For example `https://*.onrender.com` |
| `DJANGO_SECURE_SSL` | Set `False` only to run `DEBUG=False` on `http://localhost` |
| `EMAIL_BACKEND` | Console backend locally; no current feature sends email |
| `DJANGO_SUPERUSER_EMAIL`, `_PASSWORD`, `_FIRST_NAME`, `_LAST_NAME` | Optional: create an admin during the Render build |

Production (`DEBUG=False`) requires `DATABASE_URL` and never falls back to SQLite.

## Local setup

1. Clone the repository:
   ```bash
   git clone https://github.com/Ray-Christian-Romales/GabayLunas-Romales-RayChristian-G02.git
   cd GabayLunas-Romales-RayChristian-G02
   ```
2. Create and activate a virtual environment (Windows):
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=True` and your `DATABASE_URL`.
   - **Local SQLite fallback:** if `DATABASE_URL` is unset and `DJANGO_DEBUG=True`, the app uses a local `db.sqlite3` file. This works for local use only.
5. Create the tables, demo accounts and sample data, then run the server:
   ```bash
   python manage.py migrate
   python manage.py ensure_test_accounts
   python manage.py seed_data
   python manage.py runserver
   ```

To use a different cloud PostgreSQL database (for example during a demonstration), change only `DATABASE_URL` in `.env` and run the same commands.

## Deployment steps (Render + Supabase)

1. **Supabase:** open the project, click **Connect**, choose **Session pooler**, and copy the URI (user `postgres.<project-ref>`, host `aws-0-<region>.pooler.supabase.com`, port 5432). URL-encode special characters in the password.
2. **Render:** New, Web Service, connect this repository, branch `main`, Language Python 3, Region Singapore, Instance Free.
   - Build command: `./build.sh`
   - Start command: `gunicorn gabaylunas.wsgi:application`
3. **Environment variables on Render:** `DJANGO_SECRET_KEY` (generated), `DATABASE_URL` (the Session pooler URI), `DJANGO_CSRF_TRUSTED_ORIGINS=https://*.onrender.com`, `DJANGO_ALLOWED_HOSTS=.onrender.com`. Do not set `DJANGO_DEBUG`.
4. `build.sh` installs requirements, runs `collectstatic --no-input` and `migrate` on every deploy; WhiteNoise serves the static files.
5. **Once**, from a local terminal whose `.env` points at the hosted database:
   ```bash
   python manage.py ensure_test_accounts
   python manage.py seed_data
   ```
   `seed_data` resets the demo review statuses, so it is not part of `build.sh`.
6. Open the live URL in a private window and test login, the Gabay symptom check, a reviewer approval and an invalid URL (custom 404).

## Branching workflow

Work branches (`feature/`, `deploy/`, `chore/`, `fix/`, `docs/`, `style/`) start from `develop` and are merged by pull request into `develop`. `develop` is merged into `main` by pull request (merge commit). Render deploys from `main`.

## Roles

- **Citizen User:** self-registers.
- **Medical Reviewer / Admin:** created with `ensure_test_accounts`, `createsuperuser`, or the shell (never by public registration).

## Running tests

Run the automated test suite (13 tests covering access control, validation, redirect-after-POST, custom 404 and approval rules):

```bash
python manage.py test
```

> **Database note:** when `test` is in `sys.argv`, `settings.py` uses an in-memory SQLite database. Supabase's pooler does not allow Django to drop its temporary test database, so tests never touch the hosted database.

## Known limitations and future work

- No public landing page yet: `/` sends logged-in users to their dashboard and anonymous users to `/login/`.
- No email password reset (no SMTP provider configured).
- Some seeded FDA registration numbers and facility phone numbers are `VERIFY-nn` placeholders until the verified data branch (`chore/seed-verified-data`) is merged.
