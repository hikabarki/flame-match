# Flame Match · FastAPI edition

A Tinder-inspired, independently branded, adults-only dating web application. Version 2 replaces the earlier SQLite prototype with a modular Python/FastAPI backend, Supabase Auth, and PostgreSQL. The responsive browser UI calls the same-origin FastAPI API; the browser never connects to the private dating database directly.

**Status:** production-oriented source candidate, not yet a deployed or security-certified service. Local API tests pass; live Supabase integration, PostgreSQL integration, Vercel build and browser end-to-end verification remain release gates. No hosted resources are created by the source code or setup commands unless you explicitly execute the provisioning steps.

## Architecture

```text
Browser (responsive HTML / CSS / JavaScript)
  │ HTTPS, HttpOnly cookies, same-origin JSON requests
  ▼
FastAPI / Python (Vercel-compatible main.py)
  ├── Supabase Auth REST API: signup, verified login, refresh, logout, deletion
  └── psycopg → Supabase PostgreSQL transaction pooler
                  └── private flame schema: profiles, photos, swipes,
                      matches, messages, blocks, reports, rate limits
```

All dating business logic is Python; SQL implements persistence, constraints, indexes, and database permissions. No database password, service secret, or real user data belongs in the repository. The `flame` schema is not exposed in the Supabase Data API. The dedicated backend role is intentionally trusted by the database, while FastAPI performs per-user authorization. RLS denies browser roles access; it does **not** substitute for FastAPI's row-level checks for the backend role.

## Features

- Supabase email/password registration, confirmation-required login and refreshable secure cookie sessions.
- Adult self-attestation (18+), immutable birth date after onboarding, editable profiles, city and preferences.
- Reciprocal gender/age preference discovery, touch gestures, keyboard and button swipes.
- Atomic, duplicate-resistant mutual matching with pair advisory locks.
- Match-only chat, polling, bounded message history with cursor pagination, unmatch.
- Blocking and reporting; block removes match and message history and prevents further interaction.
- Private JPEG photo handling, size and pixel limits, EXIF stripping, no public image URLs.
- Password-confirmed account deletion through Supabase Auth with database FK cascades.
- Request limits, CSRF checks, strict CSP, explicit CORS avoidance, parameterized SQL, durable write throttling and scoped database role.
- Health/readiness endpoints, Dockerfile, CI configuration, unit/API tests and disposable PostgreSQL integration tests.

## Repository layout

```text
main.py                     ASGI entry point
app/
  main.py                   FastAPI routes and middleware
  config.py                 Environment configuration
  auth.py                   Supabase identity/session adapter
  models.py                 Pydantic request validation
  db.py                     PostgreSQL repository and match logic
  images.py                 Safe image processing
static/                     Browser frontend
supabase/
  migrations/               Initial schema migration
  api_role.sql              Backend grants and RLS policy setup
  maintenance.sql           Operator maintenance query
  README.md                 Database setup and verification
tests/                     API and PostgreSQL integration tests
.github/workflows/ci.yml    CI with disposable PostgreSQL
docs/                      API contract, release and security notes
```

## Local development

Python 3.12 recommended. From the project directory:

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests that require a disposable database skip unless `TEST_DATABASE_URL` is provided. All other API tests run with mocked external identity/database adapters. Do not point tests at a real production database.

The UI and health endpoint run without Supabase, but signup/login and dating operations require a configured backend. For local development, copy `.env.example` to `.env` for reference; export those values in your shell (or install `python-dotenv` and use `uvicorn --env-file .env`). Never commit `.env`.

```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
```

Open `http://127.0.0.1:8000`. Use the exact configured origin, not `localhost` if the origin is `127.0.0.1`. The application deliberately disables insecure cookies on non-local hosts.

## Later deployment (not executed)

1. Follow [Supabase setup](supabase/README.md) in a dedicated staging project. Use a strong dedicated DB role password and a TLS-verified connection string.
2. Import the repository into Vercel using the native FastAPI framework. Root `main.py` exports `app`; the bundled `static/` directory is served by FastAPI. No frontend build is necessary.
3. Set all environment variables from `.env.example` in Vercel's environment settings. `APP_ORIGIN` must exactly equal the HTTPS application URL and `COOKIE_SECURE=true`. Configure separate staging and production credentials. Do not place server secrets in browser bundles or GitHub files.
4. Configure Supabase Auth email confirmation, Site URL and SMTP; verify redirect behavior. Test two confirmed adult accounts with independent browser sessions.
5. Complete [release gates](docs/RELEASE.md) before accepting actual users. The Vercel deployment and Supabase migration have not been run.

## API

All app routes use `/api`. Generated OpenAPI is in `docs/openapi.json`; interactive API documentation is deliberately disabled at runtime to minimize exposed surface. See [API reference](docs/API.md).

## Security and limitations

See [SECURITY.md](SECURITY.md) and [release gates](docs/RELEASE.md). Self-declared birth dates are not verified identity; the app is not ready for unrestricted public signups. User photos are stored in private PostgreSQL for the initial release candidate; move to private object storage after access-policy and moderation design is validated. Chat uses polling, not realtime sockets. The app has report intake, not a full moderation console. Matching is based on preference filters, not AI ranking. No subscriptions, advertising, precise location tracking, or payment processing are included.
