# Private media integrity audit

Run from the repository root with the API environment configured:

```bash
python api/scripts/audit_private_media.py
```

The command is strictly read-only. It reads asset rows and issues bounded-by-database `HeadObject` checks only for validated private object keys. It reports malformed references, source/bucket mismatches, and missing objects. It never uploads, overwrites, or deletes records or objects. A non-zero exit indicates findings, missing configuration, or an audit failure.

Orphan-object listing is intentionally skipped: current object keys are organized by project, not by a verified owner namespace. Do not run manual cleanup based only on this report. Any future cleanup must be a separate, reviewed workflow with an explicit owner-approved dry run.
