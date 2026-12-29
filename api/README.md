# Private media integrity audit

Run from the repository root with the API environment configured:

```bash
python api/scripts/audit_private_media.py
```

The command is strictly read-only. It reads asset rows and issues bounded-by-database `HeadObject` checks only for validated private object keys. It reports malformed references, source/bucket mismatches, and missing objects. It never uploads, overwrites, or deletes records or objects. A non-zero exit indicates findings, missing configuration, or an audit failure.

Orphan-object listing is intentionally skipped: current object keys are organized by project, not by a verified owner namespace. Do not run manual cleanup based only on this report. Any future cleanup must be a separate, reviewed workflow with an explicit owner-approved dry run.


## Operator report options

The default output is a concise human-readable summary. Use JSON when piping the report into an internal monitoring or review workflow:

```bash
python api/scripts/audit_private_media.py --format json
python api/scripts/audit_private_media.py --batch-size 100 --max-assets 500
```

- Batch size is bounded to 1–1,000 rows; the default is 250.
- An optional asset cap (maximum 1,000,000) supports deliberately partial, bounded audits.
- The report includes a UTC generation time, duration, scope, aggregate issue counts, and at most 500 finding samples.
- Exit code 0 means no findings, 1 means findings were detected, and 2 means the audit could not safely complete or is not configured.
- Permission, throttling, network, and other non-404 storage errors abort the audit. They are never classified as missing objects.
- The command does not persist reports or expose a public endpoint. Keep generated reports in the authorized operator environment and handle them as internal operational data.


## Admin operational health snapshot

An authorized operator can request a secret-free system snapshot:

```bash
curl -H "Authorization: Bearer $STUDIO_ADMIN_SECRET" \
  http://localhost:8000/api/admin/operations/health
```

The endpoint reports database connectivity, queue counts, worker heartbeat freshness, whether authentication and private storage are configured, YouTube OAuth configuration presence, and whether payments remain offline. It does not return credentials, tokens, connection strings, bucket names, or storage endpoints. Storage status is configuration-only; this endpoint does not contact or modify the object store. A degraded status indicates that database or authentication configuration needs operator attention. Protect the admin secret and keep this endpoint behind the deployment's trusted network/access controls.
