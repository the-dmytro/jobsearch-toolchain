---
name: jobsearch-crm-analytics
description: Explain and query the jobsearch analytics views (funnel, weekly activity, response latency, source effectiveness, pipeline aging, score outcomes) read-only through the configured store, and set up the optional CRM UI. Use when the user asks how the search is going, which sources work, or wants the CRM.
---

# jobsearch-crm-analytics

## Workspace first

Resolve the private data workspace: the `--root` the user gave, else `$JOBSEARCH_WORKSPACE`, else the current directory if it contains `.jobsearch-workspace.toml`. If none resolves, offer the `jobsearch-setup` skill. Run every CLI command as `jobtracker <cmd> --root "<workspace>"`. Never write inside the plugin's own folder. If `jobtracker` is not on PATH, the plugin's startup hook installs it, or run `pip install "git+https://github.com/the-dmytro/jobsearch-toolchain"`.

## Analytics views

Migration 006 (`jobtracker/resources/migrations/006_analytics_views.sql`, applied by `jobtracker migrate` on PostgreSQL) defines read-only views:

| View | Answers |
| --- | --- |
| `v_funnel_summary` | counts per pipeline stage |
| `v_weekly_activity` | opportunities, applications, interviews per week |
| `v_response_latency` | time from application to response |
| `v_source_effectiveness` | which sources produce responses and interviews |
| `v_pipeline_aging` | open applications by days since last update |
| `v_score_outcomes` | fit score against outcome |

Tables and columns: [ERD](../../Docs/DB/ERD.md); store rules: [shared store](../../Docs/DB/SHARED_STORE.md).

## Querying

1. Resolve the store from `[store]` in the workspace config and the environment's connector (see `jobsearch-environment`). The views exist only in PostgreSQL; for SQLite say so and answer from the local tables or `jobtracker export-summary --root "<workspace>"`.
2. Run `SELECT` statements only, through the configured connector. Never write, never use another database or connector as a fallback.
3. Report numbers with the date range and sample size; mark small samples as such. Do not turn them into advice about personal criteria without asking.

## Optional CRM

A Next.js UI in a separate repository: https://github.com/the-dmytro/jobsearch-crm. Setup: https://github.com/the-dmytro/jobsearch-crm/blob/main/docs/SETUP.md. It needs PostgreSQL with migrations applied and its own auth; summary in [CRM_ANALYTICS.md](../../Docs/onboarding/CRM_ANALYTICS.md). Ask before suggesting it; the core workflow does not need it.

## Guardrails

- Ask for personal facts; never invent them. They go only to ignored `profile/` files in the workspace.
- Secrets live only in the ignored `.env`; never in TOML, output, logs, commits or prompts.
- Use only the store named in `[store]` and, for a shared database, only the connector in `JOBTRACKER_STORE_CONNECTOR`. No fallback to another store or connector; a failed write is an error.
- Validate automation payloads (`jobtracker validate-payload`) before storing them.
- Never infer the database provider from the protocol (PostgreSQL is not Supabase).
- Files in `<workspace>/customization/` override plugin defaults for that item only.
