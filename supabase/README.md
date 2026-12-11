# Database setup (future phase)

This directory is a source-only migration and least-privilege role configuration. No changes have been applied to a hosted Supabase project.

1. Create a separate staging Supabase project. Keep the `flame` schema outside the Data API exposed-schema configuration. Ensure email/password signup is enabled, email confirmation required, anonymous signin disabled, and the Auth Site URL/redirect allowlist match the deployment origin. Configure SMTP and Auth rate limits.
2. Apply `migrations/20261211000000_initial.sql` as the migration owner using the Supabase CLI migration workflow or an authorized SQL connection. Use the migration history workflow rather than re-running a migration that was already applied. The file is initial DDL for a fresh schema; do not apply to the old SQLite database.
3. In a secure PostgreSQL admin session create a dedicated non-owner role: `CREATE ROLE flame_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;`. Set a unique password securely, e.g. with `psql`'s `\password flame_api` prompt. Do not include the generated password in SQL committed to GitHub. Then apply `api_role.sql` once.
4. Copy the project's transaction-pooler host and project ref. Construct the dedicated role connection using the format `flame_api.PROJECT_REF`, port 6543, and the correct database name. Validate custom-role connectivity in staging. Prefer `sslmode=verify-full` with the Supabase root certificate available to the runtime. URL-encode password special characters. Never use the admin `postgres` account for the web API. The Python adapter disables prepared statements for transaction-pooler compatibility.
5. Store `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_SECRET_KEY` in deployment secrets. The secret is used only by the server for account deletion; rotate if leaked. Never embed it in client code.
6. Run a readiness probe and the end-to-end checklist. Verify that anon/authenticated roles cannot access any `flame` table, and that the dedicated API role cannot read reports, alter schema, or delete unrelated users. Check Supabase security/performance advisors and query plans. Confirm actual Supabase Auth signup, email confirmation and deletion.
7. Schedule `maintenance.sql`'s counter cleanup as a separate maintenance role. Define and implement report retention before launch. Never give the browser access to raw report data.

For local CI, `tests/test_postgres.py` uses a disposable PostgreSQL database with a minimal fake `auth.users` table; the CI workflow runs DDL and role setup. This validates SQL behavior but does not validate live Supabase Auth or its pooler.

References: https://supabase.com/docs/guides/database/connecting-to-postgres and https://supabase.com/docs/guides/database/postgres/row-level-security.

## Google and email authentication

Google is the only intended social provider; email/password remains enabled for any valid email domain. Disable other OAuth providers and anonymous sign-in. Require email confirmation and a minimum password length of 10. Configure Google OAuth in Google Cloud (web application), authorized redirect URI `https://lpuhvkfphsxohffcrplv.supabase.co/auth/v1/callback`, and enter the OAuth client ID and secret in Supabase Authentication > Providers > Google. Keep credentials out of Git. Allow the exact app origin plus `/api/auth/google/callback` in Supabase Auth URL Configuration (localhost for development and the final HTTPS origin for production). Google uses server-generated PKCE with a short-lived HttpOnly verifier cookie; new users complete adult-only onboarding before discovery. Email signup uses the standard confirmation flow. Configure the **Reset password** email template to use the following link (fragment keeps recovery token out of app request logs):

```html
<a href="{{ .SiteURL }}/#reset={{ .TokenHash }}">Reset password</a>
```

Use custom SMTP for real user delivery and set appropriate auth rate limits. Test Google signup, existing account linking, email confirmation, recovery expiration/replay, and logout on a deployed staging origin. Google-only users can set a password through recovery before using the existing password-confirmed account deletion. The server never exposes access/refresh tokens to JavaScript.
