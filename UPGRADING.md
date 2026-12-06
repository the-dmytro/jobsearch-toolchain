# Upgrading

## v0.2.x to v0.3.0

1. Install the toolchain as a package (`pip install .` or a built wheel); you no longer need to work inside a checkout. Your data workspace can be any folder: pass `--root DIR` (default: the current directory).
2. To keep using the checkout as the workspace, nothing moves: `config/jobsearch.toml`, `profile/`, `.env` and `outputs/` stay where they are. Run `jobtracker init --root .` once to add `.jobsearch-workspace.toml` (existing files are never overwritten), then `jobtracker doctor --root .`.
3. Packaged resources moved under `jobtracker/resources/`: `db/migrations` to `migrations`, `db/ci` to `ci_sql`, `db/seeds` to `seeds`, `schemas/` to `schemas`, `config/*.example.*` to `config_templates/`, `profile/templates/generic` to `profile_templates/generic`. Update scripts, bookmarks and `psql -f` calls; load them from code with `importlib.resources` (`jobtracker.resources.resource(...)`).
4. Relative paths of every command, including `validate-payload`, `build-local-index`, `parse-upwork-alerts`, `fetch-greenhouse-jobs`, `benchmark-sources`, `doctor`, `run` and `calendar`, now resolve from `--root`. Scripts that relied on a command ignoring `--root` or on the checkout being the default root must pass `--root`.
5. Integrations that read `jobtracker.__version__` now see the installed distribution version (0.3.0).
6. After upgrading the toolchain, `doctor` warns when the pin file is missing, reports an action item when its `schema` is older than the packaged migrations (run `jobtracker migrate` for PostgreSQL stores, then update the pin), and errors when the pin's `toolchain` range excludes the installed version.
7. The CRM moved to [jobsearch-crm](https://github.com/the-dmytro/jobsearch-crm). If you deployed `crm/` (for example on Vercel), repoint the project to that repository and set its root directory to the repository root, keep your environment variables, and redeploy. Follow its [setup guide](https://github.com/the-dmytro/jobsearch-crm/blob/main/docs/SETUP.md); its `schema-compat.json` states which migrations it needs.

## v0.1.x to v0.2.0

1. Back up ignored `profile/`, `config/jobsearch.toml`, `.env`, and `outputs/` outside the public checkout.
2. Install or check out signed tag `v0.2.0` from GitHub.
3. Add `schema_version = 1` to config and profile TOML. Versionless files remain readable with a warning during v0.2.
4. Replace undocumented sections with `[paths]`, `[store]`, `[sources]`, `[mail]`, `[notify]`, and `[pipelines]`.
5. Set `[store].backend` explicitly (`sqlite` or `postgres`); there is no default. SQLite uses `outputs/jobsearch.sqlite3` unless `sqlite_path` says otherwise.
6. Update producers to emit `run`, `source_items`, and `opportunities`. Legacy `emails` and `jobs` remain read-compatible with warnings during v0.2.
7. Update plugins to a factory accepting `ConnectorBuildContext`. Zero-argument classes and instances are temporarily adapted with a deprecation warning.
8. Run offline doctor, fixture benchmark, the full test suite, and privacy scan.
9. Re-run a fixture pipeline twice and verify stable `run_key` idempotency.
10. If upgrading to PostgreSQL, migrate it and replay retained payloads with `sync-pending-runs --target-store postgres`.

## Shared store and database connectors (unreleased)

1. Remove `store.transport`, `store.connector` and `store.required_backend` from config files; they are rejected now.
2. For the PostgreSQL store, set `JOBTRACKER_STORE_CONNECTOR` in every environment (`postgres_direct` or `supabase_https`), and optionally declare `[store] hosting`.
3. Run `jobtracker migrate` to apply `007_portability_documents.sql` and `008_https_sql_gateway.sql`.
4. Optional: `jobtracker compact-db` (report), then `--apply --backup-confirmed` to drop legacy full-payload copies.
5. Make sure `profile/provider_targets.toml` exists; bundled fixture targets are no longer used in its place.

Do not copy private files into the public repository or force-add ignored paths. See the [public/private workflow](Docs/contributing/PUBLIC_UPSTREAM.md).
