# JobSearch Toolchain

A local-first, extensible toolkit for discovering opportunities, normalizing and deduplicating them, tracking search activity, and producing analysis artifacts. Python, SQLite, and local files are the standard path. PostgreSQL, hosted Supabase, mail, notifications, scheduling, and the Next.js CRM are optional layers.

## Quick start

Supported standard environments are macOS and Linux with Python 3.10 or newer. Docker is not required.

```bash
git clone https://github.com/the-dmytro/jobsearch-toolchain.git
python3 -m venv .venv
.venv/bin/pip install ./jobsearch-toolchain   # a wheel works the same way; use -e for development

# Verify deterministic collectors without personal data or network access.
.venv/bin/python -m jobtracker benchmark-sources --providers greenhouse,dou

# Create a separate data workspace with private configuration and profile files.
mkdir my-jobsearch
.venv/bin/python -m jobtracker init --root my-jobsearch
.venv/bin/python -m jobtracker doctor --root my-jobsearch --skip-network
```

The toolchain is installed once; your data lives in the workspace folder named by `--root` (default: the current directory), which does not need to contain a checkout.

`doctor` reports profile placeholders as actions until the private profile is filled. An agent can guide that process using [the kickstart protocol](Docs/onboarding/AGENT_KICKSTART.md); the same steps are available in the [documentation index](Docs/README.md).

## Install as an agent plugin

The repository is a plugin named `jobsearch` (marketplace `jobsearch-toolchain`) for four agent tools. It carries the skills, agents and, through a session-start hook, installs the `jobtracker` CLI into the plugin data directory when it is not already on `PATH` (Python 3.10 or newer is required; a failed install never blocks the session).

```bash
# Claude Code
/plugin marketplace add the-dmytro/jobsearch-toolchain
/plugin install jobsearch@jobsearch-toolchain

# Codex / ChatGPT
codex plugin marketplace add the-dmytro/jobsearch-toolchain
codex plugin add jobsearch@jobsearch-toolchain

# Mistral Vibe (no marketplace: copies the committed tree into ~/.vibe/plugins/jobsearch)
git clone https://github.com/the-dmytro/jobsearch-toolchain
jobsearch-toolchain/scripts/install-vibe-plugin   # --project DIR for a project-local install
```

Grok Build (formerly Cursor) reads `.cursor-plugin/plugin.json`: in the dashboard open Plugins & MCPs, Team marketplaces, Import from a repository, enter `https://github.com/the-dmytro/jobsearch-toolchain`, then install `jobsearch`. Details and caveats: [Docs/onboarding/INSTALLATION.md](Docs/onboarding/INSTALLATION.md#agent-plugin).

## Create your private workspace

Your profile, configuration, database and customization live in a separate, private repository, never in the plugin. Ask your agent to run the plugin skill `jobsearch-setup`, or do it by hand:

```bash
mkdir my-jobsearch && cd my-jobsearch && git init
jobtracker init --root . --workspace
git config core.hooksPath .githooks   # enables the pre-commit secret scan
```

`init --workspace` writes `.gitignore`, `AGENTS.md`, `CLAUDE.md`, `README.md`, `.githooks/pre-commit`, `customization/` and a `connectors/` skeleton in addition to `config/`, `profile/` and `.jobsearch-workspace.toml`. It never overwrites an existing file and prints what it created and skipped. Inside a workspace `jobtracker scan-pii --root .` checks tracked files for secrets only; the public repository keeps the full PII scan.

## Product layers

```mermaid
flowchart LR
  Sources["Sources and mail"] --> Payload["PAYLOAD-V1 artifacts"]
  Payload --> SQLite["SQLite default"]
  Payload --> PostgreSQL["PostgreSQL optional"]
  SQLite --> Reports["Local reports and analysis"]
  PostgreSQL --> CRM["Hosted Supabase and CRM optional"]
  Reports --> Notify["Mail and notifications optional"]
```

- Deterministic collectors: RSS, JSON-LD, HTML, JSON API, and service adapters.
- Connector factories and plugin entry points for sources, mail, stores, and notifiers.
- Idempotent local SQLite persistence plus replayable JSON payload artifacts.
- PostgreSQL migrations and analytics views, with hosted Supabase supported as a PostgreSQL provider.
- Optional Next.js CRM in a [separate repository](https://github.com/the-dmytro/jobsearch-crm) (see Related repositories).

## Related repositories

- [jobsearch-crm](https://github.com/the-dmytro/jobsearch-crm): optional Next.js UI over the PostgreSQL schema. It requires migrations applied with `jobtracker migrate`; its compatibility with this schema is pinned in its `schema-compat.json`.
- Your private workspace: a separate private folder or repository that holds your config, profile, `.env` and outputs, created with `jobtracker init --root <dir>`. Plugin-based setup is coming in a follow-up.

The ERD and DB docs stay here because this repository owns the schema.

## Private data boundary

The generated `config/jobsearch.toml`, all filled `profile/` files, `.env`, `outputs/`, local databases, and onboarding state are ignored. Templates ship inside the package under `jobtracker/resources/` and are copied into a workspace by `init`. Never force-add private files to the public repository.

## Extending and contributing

Start with [connector contracts](Docs/contracts/README.md) and [connector guides](Docs/connectors/README.md). Install out-of-tree plugins from a local path or Git URL; no PyPI publication is implied for v0.3.0. Reusable changes should be proposed through a public branch and pull request using [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
