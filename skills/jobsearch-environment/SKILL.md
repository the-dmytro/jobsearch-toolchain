---
name: jobsearch-environment
description: Set up or verify the environment the jobsearch toolchain runs in: discover config and setup notes, probe the environment, ask the user, configure the storage connector (SQLite or shared PostgreSQL), record findings and run doctor. Use for a new machine, sandbox or CI, a shared database, or when doctor or a store connection fails.
---

# jobsearch-environment

## Workspace first

Resolve the private data workspace: the `--root` the user gave, else `$JOBSEARCH_WORKSPACE`, else the current directory if it contains `.jobsearch-workspace.toml`. If none resolves, offer the `jobsearch-setup` skill. Run every CLI command as `jobtracker <cmd> --root "<workspace>"`. Never write inside the plugin's own folder. If `jobtracker` is not on PATH, the plugin's startup hook installs it, or run `pip install "git+https://github.com/the-dmytro/jobsearch-toolchain"`.

1. Discover: read `config/setup-notes.md` if present, `config/jobsearch.toml` (`[store] backend`, `hosting`) and the profile. Classify as a new project or an existing one (keep its database; only choose how this environment reaches it).
2. Probe: `jobtracker probe-environment --format text`. It changes nothing and prints no secrets. Also check your own tools (database/mail MCP) with a harmless read.
3. Ask, in one batch, only what you could not establish: where the database is hosted, SQLite vs shared PostgreSQL for a new project, which credentials the user can provide (never ask for secret values in chat).
4. Offer only realistic options (connector `hosting` matches, network reachable) with a recommendation; wait for the choice. Storage choices: [STORAGE.md](../../Docs/onboarding/STORAGE.md) (local SQLite default) and [shared store](../../Docs/DB/SHARED_STORE.md).
5. Configure: `jobtracker init --root "<workspace>"` (or `--template shared [--hosting <provider>]`); set `JOBTRACKER_STORE_CONNECTOR` and connector settings in this environment's variables or ignored `.env`; `jobtracker migrate` for a new shared database.
6. Verify: `jobtracker doctor --root "<workspace>"`.
7. Record verified findings (environment kind, network, connector, date, no secrets) in `config/setup-notes.md`.

Full procedure and connector rules: [ENVIRONMENT_SETUP.md](../../Docs/onboarding/ENVIRONMENT_SETUP.md). Problems: [TROUBLESHOOTING.md](../../Docs/onboarding/TROUBLESHOOTING.md). Report each step as done, blocked (name the host, variable or migration) or left to the user.

## Guardrails

- Ask for personal facts; never invent them. They go only to ignored `profile/` files in the workspace.
- Secrets live only in the ignored `.env`; never in TOML, output, logs, commits or prompts.
- Use only the store named in `[store]` and, for a shared database, only the connector in `JOBTRACKER_STORE_CONNECTOR`. No fallback to another store or connector; a failed write is an error.
- Validate automation payloads (`jobtracker validate-payload`) before storing them.
- Never infer the database provider from the protocol (PostgreSQL is not Supabase).
- Files in `<workspace>/customization/` override plugin defaults for that item only.
