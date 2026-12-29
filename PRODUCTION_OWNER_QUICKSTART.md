# Production owner setup quickstart

This is a handoff for the authorized adult/account owner and deployment operator. It is not a deployment authorization. Complete the existing `PRODUCTION_OWNER_RUNBOOK.md` and `PRODUCTION_LAUNCH_CHECKLIST.md` as the detailed source of truth.

## Before starting

- Assign an eligible adult/authorized owner for the domain, hosting, Supabase, storage, Google OAuth and any provider accounts.
- Agree the hosting budget, data-retention policy, incident contact and rollback operator.
- Keep passwords, API keys, OAuth secrets, recovery codes and private URLs out of chat, issues and Git.
- Do not bypass any provider's age, identity or account-ownership requirements.

## Setup order

1. **Domain and host:** owner selects the host and domain, configures DNS and firewall, enables TLS, monitoring and log retention. Keep PostgreSQL private.
2. **Authentication:** owner provisions production Supabase, reviews access policies, configures the exact HTTPS redirect/origin URLs and creates unique production credentials.
3. **Private media:** owner provisions a private S3-compatible bucket, disables public listing/access, applies least-privilege credentials and documents retention/backup.
4. **Database and recovery:** provision production PostgreSQL, configure encrypted off-host backups, run the backup integrity audit and rehearse a restore against a separate staging database.
5. **Application configuration:** create host-only root and API environment files from the repository examples. Keep service-role, storage, admin, OAuth and AI provider secrets server-side. Do not expose them through `NEXT_PUBLIC_*`.
6. **Preflight:** from the approved release checkout, run:
   ```bash
   python3 scripts/check-production-config.py --strict-production
   docker compose -f docker-compose.yml -f docker-compose.production.yml config
   ```
   Resolve every failure; do not bypass checks.
7. **Initial deployment:** build and start the stack only after owner approval. Keep `STUDIO_PAYMENTS_ENABLED=false`, `AUTO_STUDIO_GENERATION_ENABLED=false`, `AUTO_STUDIO_SFX_ENABLED=false` and `AUTO_STUDIO_MUSIC_ENABLED=false`.
8. **Live verification:** run the production smoke script from outside the host. Verify authentication, account isolation, private upload/download and cross-account denial, worker health, mobile layouts, logs and alerts.
9. **Optional integrations:** enable a read-only YouTube connection only after the channel owner completes OAuth consent and a scheduler is configured. Enable AI generation only after the owner approves provider terms, spend limits and a low-risk end-to-end test.
10. **Release approval:** record the deployed commit, CI run, DNS/TLS, auth, storage, restore, media output, monitoring and rollback evidence in `PRODUCTION_LAUNCH_CHECKLIST.md`. Any blank mandatory evidence means do not declare production ready.

## Payment and billing status

Payments are intentionally offline. Free usage and the optional user-accepted trial are separate from paid billing. No checkout or verified signed payment webhook is currently implemented. Do not enable paid activation by changing a flag or using the manual admin activation endpoint. A future merchant integration requires an eligible account owner, a reviewed provider, hosted checkout, signed idempotent webhooks, amount/account/plan validation, refund and cancellation handling, and tests.

## Completion rule

A green GitHub Actions run verifies repository automation only. It does not prove live hosting, real credentials, production database access, private storage, OAuth consent, successful provider generation, backups/restores or mobile device behavior. Mark a launch gate complete only after its real-environment evidence is recorded.
