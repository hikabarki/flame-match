# Security policy and threat model

This project is a source candidate. Do not use it for public dating activity until the release checklist is complete.

## Implemented controls

- Supabase Auth verifies the access token on each protected request; profile IDs are resolved from the verified user ID, never request-supplied identity.
- Email confirmation required. Adult eligibility is self-reported, not proof of identity. User-editable Auth metadata is only validated onboarding input.
- HttpOnly, SameSite=Strict cookies, Secure on HTTPS; exact origin and custom-header checks on mutations; no browser CORS grants. Access tokens are not placed in localStorage. Sensitive API responses are `no-store`.
- Database credentials remain in server configuration. A private PostgreSQL schema has RLS enabled and no browser-role grants. A dedicated API role has limited operation grants. FastAPI enforces authorization, because the trusted API role can see multiple users' rows.
- Parameterized SQL, DB constraints, transaction-pair locking, match participant checks and block enforcement. Public profiles do not expose email or full birth date.
- Image bytes are decoded, limited and re-encoded, stripping EXIF. Image retrieval checks eligibility or match membership. Photos are not public URLs.
- Database-backed per-user mutation counters, request body limits and bounded response queries. Provider/network-level controls are still needed for unauthenticated traffic and rejected requests. Fixed-window rate limiting is not a full DDoS defense.
- No passwords, tokens or photo payloads are returned in validation messages. The app sends request IDs for diagnostics; deploy without sensitive request logging.

## Trust boundaries and remaining work

A compromise of the backend database account can expose dating records. Use unique staging and production credentials, a restricted DB role, TLS certificate verification, network controls where available, secret rotation, and audited backups. The Auth admin secret is privileged and should be tightly managed. Supabase email delivery, secret rotation and revocation behavior must be validated in the deployed environment.

Age/identity verification, photo and message safety moderation, abuse escalation, appeals, spam/fraud defenses, password recovery, session/device management, penetration testing, accessibility review, and operator monitoring are release requirements. Reports retain free-form text after profile deletion; design a lawful retention and redaction policy. Chat deletion on blocking/unmatching means the moderation operator needs an evidence-preservation policy consistent with law, privacy and user expectations. No automatic report review is implemented.

For vulnerabilities, use a private GitHub security advisory if enabled; otherwise contact the repository owner privately. Do not post exploitable details or real user data to public issues.
