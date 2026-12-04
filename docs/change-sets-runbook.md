# Change sets runbook

Operator procedure for draft-then-commit change sets (Spec 052, ADR-051;
Spec 050 revision 6). The assistant only **prepares** changes; nothing
touches business data until a person commits them in the WebUI's
pending-changes panel, or through `POST /api/v2/change-sets/{id}/commit`.

## What the deployment runs

| Piece | Where |
|---|---|
| Change-set store | Core PostgreSQL, schema `change_sets` (stream `core.change_sets`, applied by `retriva-pg-migrate`) |
| Core routes | `/api/v2/change-sets/...` on `retriva-ingestion` (internal; called by the gateway) |
| Public API | `/api/v2/change-sets/...` on `retriva-gateway` |
| Pending-changes panel, Changes page | `retriva-webui` (shown only when the gateway answers the probe) |
| Expiry | `retriva-change-sets-expiry`: `python -m retriva.change_sets expire --every ${CHANGE_SETS_EXPIRY_INTERVAL_SECONDS:-3600}`. It prints one JSON count per run, and uses the migrator connection |

## Settings (in the env file; both Core and the gateway read them)

| Variable | Default | Meaning |
|---|---|---|
| `CHANGE_SETS_ENABLED` | `false` | Turns on the routes, the propose tools and the panel. Off: everything behaves as before |
| `CHANGE_SETS_DEFAULT_PERMISSIONS` | `*` | The default role before Entra (OP-1): `*` grants every permission, `crm:*` a whole module, or a comma-separated list such as `crm:CREATE_CAMPAIGN,crm:APPROVE_ACP` |
| `CHANGE_SETS_EXPIRY_INTERVAL_SECONDS` | `3600` | Expiry interval (at least 60) |

## `cust_0007` rollout (2026-12-04)

- **Images:**
  - `retriva-core:spec052-dfbaa5a` and `retriva-ingestion:spec052-dfbaa5a`
    (Core `dfbaa5a1b6bc`, CRM `16aed57fa880`);
  - `retriva-gateway:local` (gateway `b30a9c92120c`);
  - `retriva-webui:local` (WebUI `fe51988cac83`);
  - `retriva-core-base:local` (the migration and expiry tools).
- **Env file:** the block marked `Spec 052 rollout (2026-12-04)` at the
  end of `.env.cust_0007` sets the two image tags and
  `CHANGE_SETS_ENABLED=true`. A copy from before the rollout is at
  `.env.cust_0007.bak-pre-spec052`.
- **Migration:** `core.change_sets` version 1 (`change_sets_foundation`)
  applied.
- **Checks done at rollout:**
  - Core lists the five CRM operations (`crm.commit_company_import`,
    `crm.create_campaign`, `crm.mark_company_addressed`,
    `crm.approve_acp`, `crm.activate_acp`);
  - the gateway probe answers 200;
  - a propose / view / discard round trip through Core and the gateway
    wrote no CRM data. It left one DISCARDED change set by
    `rollout-check` on the Changes page;
  - the WebUI bundle contains the panel;
  - the expiry service logs `{"expired": 0}`.

## Checks

```bash
# Declared operations (Core):
curl -s -H 'X-Retriva-User: ops-check' http://localhost:8200/api/v2/change-sets/operations
# The WebUI probe (gateway): 200 when on, 404 when off.
curl -s -o /dev/null -w '%{http_code}\n' 'http://localhost:8202/api/v2/change-sets?limit=1'
# Expiry runs:
docker logs --tail 5 retriva-change-sets-expiry
```

## Owner walkthrough (Gate 6)

1. In the WebUI chat, ask for one change the CRM supports, for example
   "Crea la campagna 2026-TEST-IT" (no attachment needed). The
   assistant says it prepared the change, and the **pending-changes
   panel** shows it with its preview. Nothing has changed yet.
2. Ask for a second change in the same chat; it joins the same panel.
3. Remove one item; commit the other. Its result reads *Applied*; check
   the campaign in the CRM Assistant.
4. Ask for a destructive change (for example committing an approved
   import batch). Commit needs a second click that names the batch.
5. Ask for a negated change ("Non attivare l'ACP …"): no proposal.
6. Type "Sì, procedi" after a proposal: nothing is committed.
7. Open **Changes** in the menu: the past change sets show who
   proposed and who committed them.

## Rollback

Flag only (keeps the new images and the store; panel and propose tools
disappear):

```bash
# Set CHANGE_SETS_ENABLED=false in the rollout block, then:
ENV_FILE=.env.cust_0007 docker compose --project-name cust_0007 --env-file .env.cust_0007 \
  -f docker-compose.yml --profile pro up -d --no-deps \
  retriva-core retriva-ingestion retriva-worker retriva-gateway retriva-webui
```

Full (previous images):

```bash
cp -p .env.cust_0007.bak-pre-spec052 .env.cust_0007
docker tag retriva-gateway:pre-spec052 retriva-gateway:local
docker tag retriva-webui:pre-spec052 retriva-webui:local
docker tag retriva-core-base:pre-spec052 retriva-core-base:local
docker rm -f retriva-change-sets-expiry
ENV_FILE=.env.cust_0007 docker compose --project-name cust_0007 --env-file .env.cust_0007 \
  -f docker-compose.yml --profile pro up -d --no-deps \
  retriva-core retriva-ingestion retriva-worker retriva-gateway retriva-webui
```

The `change_sets` schema can stay. The previous images never read it,
and its down migration removes it if needed.
