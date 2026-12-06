# Configuration

`jobtracker/resources/config_templates/jobsearch.example.toml` is the public v1 example, packaged with the toolchain. `jobtracker init --root DIR` copies it to ignored `DIR/config/jobsearch.toml`, copies the neutral profile scaffold to ignored `DIR/profile/`, and records the toolchain range and schema number in `DIR/.jobsearch-workspace.toml` (see [workspace pin](#workspace-pin)). An optional ignored `config/jobsearch.local.toml` overlays the main file.

Relative paths are always resolved from `--root` (default: the current directory), the workspace root, never from the toolchain install or checkout location.

## Workspace pin

`init` writes `.jobsearch-workspace.toml` (never overwriting an existing one):

```toml
toolchain = ">=0.3,<0.4"   # versions of jobsearch-tracker this workspace works with
schema = "008"             # newest database migration this workspace has been brought to
```

`doctor` reports an error when the installed toolchain is outside `toolchain`, an action item when `schema` is older than the newest packaged migration (run `jobtracker migrate`, then update `schema`), and a warning when the file is missing (run `jobtracker init`).

## Supported sections

- `schema_version = 1`
- `[paths]`
- `[store]`
- `[sources.<slug>]`
- `[mail]`
- `[notify.<slug>]`
- `[calendar]`
- `[pipelines.<name>]`

Machine-readable rules are in [`jobtracker/resources/schemas/jobsearch-config.v1.schema.json`](../jobtracker/resources/schemas/jobsearch-config.v1.schema.json). Configs without `schema_version` remain readable with a deprecation warning through v0.2.

## Store

`[store].backend` is required: `"sqlite"` or `"postgres"`. There is no default and no
fallback. PostgreSQL also needs one connector per environment, named by that environment's
variable `JOBTRACKER_STORE_CONNECTOR` (never in a config file); see
[Shared PostgreSQL store](DB/SHARED_STORE.md) and [environment setup](onboarding/ENVIRONMENT_SETUP.md).

### Local-first store

```toml
[store]
backend = "sqlite"
sqlite_path = "outputs/jobsearch.sqlite3"
artifact_backend = "local"
artifact_local_path = "outputs/artifacts"
```

PostgreSQL is opt-in. Connector `postgres_direct` reads `JOBTRACKER_DATABASE_URL`; connector `supabase_https` reads `SUPABASE_URL` and `SUPABASE_SECRET_KEY` from ignored `.env` or the environment.

Merge order: `config/jobsearch.toml`, then `config/jobsearch.local.toml` (machine-local, must not change `backend` or `hosting`). The connector always comes from `JOBTRACKER_STORE_CONNECTOR`.

## Pipeline

```toml
[pipelines.jobboards]
type = "jobboard"
profile = "generic"
providers = ["example_jsonld"]
include_db = true
max_pages = 1
```

Profile facts and provider targets live in ignored `profile/` files created from the packaged `jobtracker/resources/profile_templates/generic/`.

## Config-only source

```toml
[sources.example_jsonld]
kind = "jsonld"
listing_url = "https://careers.example.invalid/jobs"
detail_limit = 10
```

Fetch it with `jobtracker fetch-source example_jsonld`. See [connector guides](connectors/README.md) for in-tree and plugin alternatives.

## Calendar

```toml
[calendar]
kind = "caldav"
url = "https://caldav.example.com/"
calendar = "Interviews"
default_timezone = "UTC"
alarms_minutes = [60, 15]
cancel_prefix = "Cancelled: "
user_env = "JOBTRACKER_CALDAV_USER"
password_env = "JOBTRACKER_CALDAV_PASSWORD"
self_emails_env = "JOBTRACKER_CALENDAR_SELF_EMAILS"
```

| Key | Default | Meaning |
| --- | --- | --- |
| `kind` | `caldav` | `caldav`, `icsdir`, or a `jobtracker.calendars` plugin slug |
| `url` | none | CalDAV discovery root (required for `caldav` unless `calendar_url` is set) |
| `calendar_url` | none | Direct calendar collection URL; skips discovery |
| `path` | `outputs/calendar` | Root-relative folder for `icsdir` |
| `calendar` | `Interviews` | Calendar name; `--calendar` overrides it |
| `default_timezone` | `UTC` | Display zone, and the zone assumed for floating or unknown times |
| `alarms_minutes` | `[60, 15]` | Reminders before start; cancelled events have none |
| `cancel_prefix` | `Cancelled: ` | Title prefix for cancelled events |
| `user_env`, `password_env` | `JOBTRACKER_CALDAV_USER`, `JOBTRACKER_CALDAV_PASSWORD` | Environment variables that hold the credentials |
| `self_emails_env` | `JOBTRACKER_CALENDAR_SELF_EMAILS` | Environment variable that lists your own addresses |
| `timeout_seconds` | `60` | HTTP timeout for CalDAV |
| `[calendar.text_rules]` | none | Extra regular expressions per text-only action, for other languages |

Literal `user`, `password`, or `token` keys are rejected. See [Calendar](onboarding/CALENDAR.md).

## Secrets

TOML stores non-secret choices only. Database URLs, mail passwords, API tokens, notification tokens, and storage keys belong in ignored `.env` using variables documented in `.env.example`.

## Validation

```bash
.venv/bin/python -m jobtracker doctor --skip-network
.venv/bin/python -m jobtracker doctor
```

Offline doctor validates only configured local components and profile readiness. The full check adds network checks only for configured connectors.
