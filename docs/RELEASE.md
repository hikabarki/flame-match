# Release checklist

## Phase 1 — source repository (current scope)

- [x] Python/FastAPI implementation, PostgreSQL data model, Supabase Auth adapter
- [x] Responsive browser UI migrated from SQLite prototype
- [x] Migration, scoped role setup, Dockerfile and CI workflow authored
- [x] Local API/unit tests pass
- [ ] Disposable PostgreSQL tests run successfully in CI (not run in authoring environment)
- [ ] Independent code/security review, dependency vulnerability audit and reproducible transitive lockfile
- [ ] GitHub publication verified

## Phase 2 — staging infrastructure (explicitly deferred)

- [ ] Provision dedicated staging Supabase project and configure email confirmation/SMTP and redirect allowlist
- [ ] Apply migration, create role, verify no browser Data API access; confirm pooler works with least-privilege role
- [ ] Configure Vercel native FastAPI project, HTTPS origin and secrets; validate static bundle and cold starts
- [ ] Run full browser tests with separate confirmed adult accounts: register, confirm, sign in, refresh, discover, mutual swipe, chat, nonparticipant rejection, block, report, unmatch, photo privacy, profile settings and account deletion
- [ ] Concurrent swipe/message/block tests; confirm duplicate matches cannot occur; test stale sessions and network errors
- [ ] Verify TLS certificates, restore backups, DB limits, p95 latency, rate counters and monitoring; configure WAF/IP abuse protection and cleanup jobs

## Phase 3 — restricted beta and public launch

- [ ] Verified adult-only onboarding, identity and photo moderation, reporting triage, evidence preservation, appeal and escalation procedures
- [ ] Password recovery, session/device controls, account lifecycle and email deliverability
- [ ] Privacy notice, terms, consent, retention/deletion procedures, jurisdiction-specific compliance review
- [ ] Moderation console with role-based access and audited access to reports; avoid storing unnecessary sensitive text
- [ ] Private object-storage migration plan, retention policy and backup restore drills; load test realistic photo and chat traffic
- [ ] Mobile and desktop browser compatibility, keyboard navigation and WCAG accessibility review
- [ ] Dependency update automation, CI required checks, branch protections and deployment rollback playbook
- [ ] Independent security review, incident-response contacts and operational ownership

No real users should be onboarded before the applicable safety, privacy and operational controls are in place. Passing the local tests is not equivalent to production readiness.
