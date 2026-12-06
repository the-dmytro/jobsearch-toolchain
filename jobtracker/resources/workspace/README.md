# My jobsearch workspace

A private repository holding my jobsearch data and configuration: profile, `config/jobsearch.toml`,
customization and connectors. It is created from the `jobsearch` agent plugin
(`jobtracker init --workspace`) and stays private; do not publish it.

- Toolchain and plugin: https://github.com/the-dmytro/jobsearch-toolchain
- CRM (optional): https://github.com/the-dmytro/jobsearch-crm

## Compatibility rule

`.jobsearch-workspace.toml` pins the toolchain range and database schema this workspace was created
for. `jobtracker doctor --root .` fails when the installed toolchain does not satisfy the pin and
reports pending migrations; update the pin deliberately after migrating.

## Layout

| Path | Purpose |
| --- | --- |
| `profile/`, `config/` | Personal facts and configuration (tracked; the repository is private). |
| `customization/` | Overrides of plugin defaults: agents, prompts, templates. |
| `connectors/` | Out-of-tree connectors (`pip install -e connectors`). |
| `.env` | Credentials (ignored, never committed). |
| `outputs/`, `*.sqlite*` | Generated output and local databases (ignored). |

Start with the `jobsearch-setup` skill in your agent, then `jobtracker doctor --root . --skip-network`.
Enable the secret scan with `git config core.hooksPath .githooks`.
