# /super-deploy

Post-merge delivery stage for `super-board`.

Verifies `staging` against `verify_commands`, checks or triggers staging deployment, runs smoke/health checks, and opens a human-gated promotion PR (`staging → main`) with full evidence and rollback notes. Never auto-deploys to production.
