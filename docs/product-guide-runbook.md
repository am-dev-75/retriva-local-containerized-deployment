# Product guide runbook

Operator procedure for the system product-guide knowledge base
(`retriva-product-guide`): Spec 051 and ADR-050 in `retriva-core`. The
guide's source is the `retriva-user-guide` repository, tagged per platform
release.

Only the operator changes this knowledge base, and only with the command
below, run inside the Core container. Over HTTP it is read-only for
everyone, with no override.

## 1. Prepare

```bash
# The guide for the release being deployed.
git -C ../retriva-user-guide fetch --tags
git -C ../retriva-user-guide checkout 1.10.0

# The deployment's feature flags only (never the whole .env).
grep -E '^(export )?[A-Z][A-Z0-9_]*_ENABLED=' .env > /tmp/guide-flags.env

# Copy both into the Core container.
docker compose cp ../retriva-user-guide/. retriva-core:/tmp/guide-1.10.0
docker compose cp /tmp/guide-flags.env retriva-core:/tmp/guide-flags.env
```

## 2. Validate and plan (nothing is written)

```bash
docker compose exec retriva-core python -m retriva.product_guide validate \
  --edition /tmp/guide-1.10.0 --version 1.10.0 --features /tmp/guide-flags.env

docker compose exec retriva-core python -m retriva.product_guide plan \
  --edition /tmp/guide-1.10.0 --version 1.10.0 --features /tmp/guide-flags.env \
  --all-known
```

`plan` reports one action per collection:

| Action | Meaning |
|---|---|
| `create` | the guide is not there yet |
| `update` | an older edition is there |
| `unchanged` | this edition is already there |
| `blocked` | another knowledge base uses the reserved name, or the reserved id belongs to a knowledge base not created by this command. Rename that knowledge base with the tenant's agreement, then plan again. |

## 3. Apply

```bash
docker compose exec retriva-core python -m retriva.product_guide apply \
  --operator "<your name>" \
  --edition /tmp/guide-1.10.0 --version 1.10.0 --features /tmp/guide-flags.env \
  --all-known
```

- `--all-known` covers every collection that has a knowledge base in
  Core's registry. Pass `--collection <name>` (repeatable) instead to
  target specific collections.
- Core needs `--tenant <id>` when it resolves tenants from the gateway
  header (`RETRIVA_JOBS_TENANT_RESOLVER=gateway_header`). With the fixed
  resolver the configured tenant is used.
- `apply` ingests every page through the normal ingestion pipeline and
  waits for the jobs (up to 30 minutes). A collection whose ingestion
  fails keeps its previous edition. Run `apply` again to resume:
  collections that are already done report `unchanged`.
- The exit code is 0 only when every collection succeeded or was
  unchanged.

## 4. Check

```bash
docker compose exec retriva-core python -m retriva.product_guide status \
  --all-known --edition /tmp/guide-1.10.0 --version 1.10.0 \
  --features /tmp/guide-flags.env
```

Every collection should show `matches: true`. The audit records, which
hold no content, are appended to
`/app/storage/product-guide/evidence/evidence.jsonl` in the Core storage
volume.

Then enable the guide in the gateway (Spec 050):
`AGENT_SYSTEM_KB_ID=retriva-product-guide`.

## When it runs

- **After each release** that changes the guide: steps 1–4 with the new
  tag.
- **When a new tenant is onboarded:** steps 1–4 with
  `--collection <new collection>` once its collection exists.
- Old versions of guide pages are cleaned up by the existing
  superseded-version cleanup command (Spec 031), unchanged.

## Rollback

1. Unset `AGENT_SYSTEM_KB_ID` in the gateway and restart it. Answers stop
   using the guide immediately.
2. Optionally remove the knowledge base:

   ```bash
   docker compose exec retriva-core python -m retriva.product_guide remove \
     --operator "<your name>" --all-known
   ```
