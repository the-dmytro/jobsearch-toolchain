# Changelog

All notable changes use semantic versions. The project is distributed from signed GitHub tags; PyPI publication is not part of v0.2.0.

## [0.3.0] - 2026-12-06

### Added

- Agent plugin distribution: the repository is the `jobsearch` plugin of the `jobsearch-toolchain` marketplace for Claude Code (`.claude-plugin/`), Codex / ChatGPT (`.agents/plugins/marketplace.json`, `plugin.json`), Grok Build (`.cursor-plugin/plugin.json`) and Mistral Vibe (`ai.mistral.vibe/hooks.toml`, `scripts/install-vibe-plugin`). Session-start hooks install the `jobtracker` CLI into the plugin data directory when it is not on `PATH`.
- `jobtracker init --workspace` writes a private-workspace template (`.gitignore`, `AGENTS.md`, `CLAUDE.md`, `README.md`, `.githooks/pre-commit`, `customization/`, `connectors/` skeleton) without overwriting existing files.
- `jobtracker scan-pii [--root] [--deny-list] [--mode public|workspace]`; the logic moved to `jobtracker/pii.py` and `scripts/scan_pii.py` is a wrapper that keeps the public-repository behavior. Workspace mode (default when `.jobsearch-workspace.toml` exists) checks secrets only and applies a deny-list only when `--deny-list` is passed, since a workspace tracks its owner's own details.
- `jobsearch-tracker` builds as a wheel (`[build-system]`, package data); the wheel contains SQL migrations, schemas, config and profile templates (`jobtracker/resources/`) and the provider fixtures (`jobtracker/fixtures/`), so a checkout is no longer needed to run the toolchain.
- Workspace pin: `init` writes `.jobsearch-workspace.toml` (`toolchain = ">=0.3,<0.4"`, `schema = "<latest migration>"`) and never overwrites an existing one. `doctor` reports an error when the running toolchain does not satisfy the pin, an action item when the workspace schema is older than the packaged migrations (`jobtracker migrate`), and a warning when the pin file is missing.
- `tests/test_wheel_install.py` builds the wheel, installs it into a clean virtual environment and runs `init`, `doctor` and `benchmark-sources` in an empty folder; CI runs it in the Python job.
- A test that the Python payload validator and the shipped `automation-payload.v1.schema.json` agree on fixtures.
- `json_api` board sources read `applyUrl`, `workplaceType`, `isRemote` and `publishedAt`, accept `company_names` (token to company), and keep jobs without an `id` distinct by URL.
- Source option `opportunity_type` (`employment` default, `freelance_project`); the allowed values live in `jobtracker.core.models.OPPORTUNITY_TYPES` and are validated in config; `Candidate` carries `opportunity_type`.
- Workable and Personio public-ATS sources (`workable`, `personio`, with fixtures and provider targets); `[sources.<slug>]` may omit `kind` to configure a registered source.
- `hacker-news` source: reads the latest monthly "Who is hiring?" thread and keeps top-level posts matching the configured `role_lane`; bounded by `max_comments`.
- Work-model inference uses a locale-keyed table (`WORK_MODEL_TERMS`: English, Ukrainian, Spanish) instead of a flat list; `_infer_work_model` accepts an optional `locales` argument.
- RSS source options: `company_path`, `channel_company_path`, `location_path`, `work_model_path`, `work_model_map`, `department_path` and `company_title_separator`; a response that is not an RSS channel now yields a partial run.
- HTML source card options: `item_selector`, `title_selector`, `company_selector`, `location_selector`, `summary_selector`, `require_items`, `strip_query` and `engagement_type`.
- Sitemap source option `jsonld_details` (with `detail_limit`) enriches matching URLs from the detail page's JobPosting JSON-LD; the sitemap URL stays the identity.
- `scripts/check_docs.py` accepts an optional private placeholder vocabulary (`--vocabulary` / `CHECK_DOCS_VOCABULARY`, scope folder `--vocabulary-scope` / `CHECK_DOCS_VOCABULARY_SCOPE`, default `profile`); without a file it is a no-op. Example: `examples/check-docs-vocabulary.example.toml`.

### Changed

- **Breaking:** the CRM moved to the [jobsearch-crm repository](https://github.com/the-dmytro/jobsearch-crm); `crm/` is removed from this repository and its CI job is gone. This repository keeps the schema, migrations and ERD.
- **Breaking (paths):** packaged resources moved with `git mv`: `db/migrations` to `jobtracker/resources/migrations`, `db/ci` to `jobtracker/resources/ci_sql`, `db/seeds` to `jobtracker/resources/seeds`, `schemas/` to `jobtracker/resources/schemas`, `config/*.example.*` to `jobtracker/resources/config_templates/`, `profile/templates/generic` to `jobtracker/resources/profile_templates/generic`. Code loads them with `importlib.resources`; `init` works in an empty folder.
- Every subcommand accepts `--root` (default: the current directory) and resolves relative paths from it, including `validate-payload`, `build-local-index`, `dedupe-candidates`, `parse-upwork-alerts`, `fetch-greenhouse-jobs`, `benchmark-sources`, `doctor`, `run` and `calendar`. The library no longer falls back to the repository checkout as a default root.
- `jobtracker.__version__` comes from package metadata (it was out of step with `pyproject.toml`); both are 0.3.0.
- `.gitignore` no longer carves out `profile/templates`; any file under `profile/` is private.

## [0.2.0] - Not tagged; first published in 0.3.0

### Added

- Frozen v1 schemas for config, profile, automation payload, and doctor reports.
- Connector build context and factory entry points for sources, mail, stores, notifiers, calendars and database connectors.
- Local-first SQLite store, schema tracking, idempotent run replay, and PostgreSQL payload sync.
- Provider-neutral `fetch-source`, agent-led onboarding, manual setup book, plugin fixtures, and public-safety checks.
- Optional calendar connector: `jobtracker calendar` subcommands, iCalendar/iTIP parsing, CalDAV and offline `icsdir` backends, the `jobtracker.calendars` entry-point group, and the `[calendar]` config table (backward-compatible CFG-V1 and CONNECTOR-V1 amendments).
- Database connectors (DB-CONNECTOR-V1, `jobtracker.db_connectors`): `postgres_direct` for any PostgreSQL host and `supabase_https` (migration `008`) for Supabase over HTTPS in HTTP-only sandboxes, plus a blueprint for new connectors.
- Environment-agnostic configuration: the repository config declares the database (`backend`, optional `hosting`); each environment selects its connector with its own variable `JOBTRACKER_STORE_CONNECTOR`.
- `probe-environment`: runtime capabilities, repository state and each connector's status, without identifying the platform or changing anything.
- Environment setup guide with an agent procedure, `config/setup-notes.example.md`, `config/jobsearch.shared.example.toml`, `init --template sqlite|shared [--hosting …]`, `scripts/environment/setup.sh` and `scripts/environment/verify.sh`.
- Migration `007_portability_documents.sql` (`documents`, `opportunity_texts`, compact opportunity-card columns); `documents put/list/get`, `record-application`, `prune-local` and `compact-db` commands.
- Shared PostgreSQL automation state (processed messages, sent reports, run events) and store receipts with readback on `run` and `upsert-run`.

### Fixed

- `sync-pending-runs` commits each run before reading it back and marking it synced, so an interrupted replay no longer leaves "synced" marks for writes that were never committed; the provider row is written inside the run's transaction.
- `sync-pending-runs` records the payload hash for runs stored before `payload_sha256` existed (equal opportunity and evaluation counts) instead of rewriting them on every replay (`hashes_recorded` in the summary).
- `documents put/list --organization` finds organizations with non-ASCII names by their stored name.
- The test suite no longer reads a real `config/jobsearch.toml`, `.env`, or `JOBTRACKER_*`/`SUPABASE_*` variables (`tests/hermetic.py`).
- Two connector-isolation tests failed on CI jobs without `psycopg`; they now accept the missing-dependency error, which is still a failure with no fallback.

### Changed

- Canonical development moves to the public `jobsearch-toolchain` repository.
- SQLite with local artifacts is the standard setup; PostgreSQL, Supabase, mail, notifications, scheduling, and CRM are optional.
- All configured relative paths resolve from the selected project root.
- The optional CRM now uses Next.js 16.3.0, keeps its scaffold CLI development-only,
  and ships with an npm lockfile that audits with zero known vulnerabilities.
- **Breaking:** `[store].backend` is required (no implicit default); the PostgreSQL store also requires `JOBTRACKER_STORE_CONNECTOR` in each environment. Every command uses only the configured store and connector, with no fallback to another store, connector or location.
- Mail state (`fetch-mail-folder`, `send-report-email`) lives in the configured store and requires the config file.
- A missing `profile/provider_targets.toml` is an error instead of silently using bundled fixture targets; source collection reads `[sources]` through the one config loader and never substitutes the example config.
- With PostgreSQL, duplicates are decided by the database only; local payload history is used only with SQLite.
- PostgreSQL report artifacts follow `store.artifact_backend`; a failed upload is an error.
- PostgreSQL rows no longer copy the full payload into `metadata`; full job texts follow `store.text_retention`.
- Replaying a payload with an application updates the existing application instead of inserting a duplicate.
- `sync-pending-runs` replays one file per `run_key` and does not overwrite a stored run that has more evaluations.
- After a verified PostgreSQL `run`, intermediate payloads are pruned (`store.auto_prune`).
- Persisting a collected run requires the configured store; `collect_provider_run` takes `store` only.

### Removed

- Personalized public templates, default targeting, embedded cadence, temporary environment exceptions, and unsupported connector examples.
- The `jobtracker.payloads` wrappers (use `PostgresJobStore`) and the unused `JOBTRACKER_STORE_BACKEND` setting.
