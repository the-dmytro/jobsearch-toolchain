---
name: jobsearch-setup
description: Create a private jobsearch workspace (profile, config, SQLite store, git hooks) and walk through first-time onboarding, or migrate an old fork checkout to the workspace layout. Use when the user starts a job search with this toolchain, has no workspace, or asks to upgrade from the old combined jobtracker/profile checkout.
---

# jobsearch-setup

## Workspace first

Resolve the private data workspace: the `--root` the user gave, else `$JOBSEARCH_WORKSPACE`, else the current directory if it contains `.jobsearch-workspace.toml`. If none resolves, offer the `jobsearch-setup` skill. Run every CLI command as `jobtracker <cmd> --root "<workspace>"`. Never write inside the plugin's own folder. If `jobtracker` is not on PATH, the plugin's startup hook installs it, or run `pip install "git+https://github.com/the-dmytro/jobsearch-toolchain"`.

## Create a workspace

1. Ask where it should live (a private folder outside the plugin). Then:
   ```bash
   jobtracker init --root <dir> --workspace
   cd <dir> && git init && git config core.hooksPath .githooks
   ```
2. Suggest creating a PRIVATE remote for it; never a public one. Do not push without the user's explicit go-ahead.
3. Follow the stages of [the kickstart protocol](../../Docs/onboarding/AGENT_KICKSTART.md), adapted: the workspace replaces the clone, so there is no `.venv` and every command is `jobtracker <cmd> --root "<workspace>"`.
   - Boundary and environment: ask what is optional (mail, notifications, PostgreSQL/Supabase, CRM, scheduling), then use `jobsearch-environment`.
   - Prove the fixture core: `jobtracker benchmark-sources --providers greenhouse,dou --root "<workspace>"`.
   - Interview the user in small groups (CV, targets, constraints, compensation, tone, evidence, sources, mail, calendar, storage, automation) and confirm before writing `profile/*` and `config/jobsearch.toml`.
   - Readiness order: fixture demo, complete profile, `jobtracker doctor --skip-network`, fixture pipeline run twice with the same run key, live sources, optional services, scheduling.
   - Check `git status --ignored --short`: private files must be ignored or tracked only in the private workspace repo. Never `git add -f` secrets.
4. Report completed stages, passed checks, blockers and the next safe action. Do not report unavailable optional checks as passed.

## Migrate from the old fork layout

A checkout containing `jobtracker/` and `profile/` together is the old layout.

1. Back up `profile/`, `config/`, `outputs/` and `.env` outside the checkout.
2. Create a new workspace (above) and copy those four items in; keep them, remove the toolchain code (`jobtracker/`, `scripts/`, `tests/`, packaging files).
3. Run `jobtracker init --root <dir> --workspace` to add the workspace template; existing files are never overwritten.
4. Run `jobtracker doctor --root <dir>`.

Details and path changes: [UPGRADING.md](../../UPGRADING.md).

## Guardrails

- Ask for personal facts; never invent them. They go only to ignored `profile/` files in the workspace.
- Secrets live only in the ignored `.env`; never in TOML, output, logs, commits or prompts.
- Use only the store named in `[store]` and, for a shared database, only the connector in `JOBTRACKER_STORE_CONNECTOR`. No fallback to another store or connector; a failed write is an error.
- Validate automation payloads (`jobtracker validate-payload`) before storing them.
- Never infer the database provider from the protocol (PostgreSQL is not Supabase).
- Files in `<workspace>/customization/` override plugin defaults for that item only.
