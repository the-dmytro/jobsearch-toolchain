# Installation

Standard support is macOS and Linux with Python 3.10 or newer. Docker, Node.js, PostgreSQL, and Supabase are not required for the core.

```bash
git clone https://github.com/the-dmytro/jobsearch-toolchain.git
python3 -m venv .venv
.venv/bin/pip install ./jobsearch-toolchain
.venv/bin/python -m jobtracker benchmark-sources --providers greenhouse,dou
```

Create the data workspace anywhere (it does not need to be the checkout):
`.venv/bin/python -m jobtracker init --root /path/to/workspace`. Use `-e ./jobsearch-toolchain` instead
of a plain install when developing the toolchain itself.

Use the activation command for convenience if desired, but documentation keeps explicit `.venv/bin/` paths so the selected interpreter is clear.

For development, also run `.venv/bin/pip install -r requirements-dev.txt`. Install
optional capabilities only when selected: `-e '.[postgres]'`, `-e '.[supabase]'`, or
`-e '.[legacy-import]'`. The project makes no Windows support claim in v0.3.0.

## Agent plugin

Instead of cloning and installing by hand, install the `jobsearch` plugin (marketplace `jobsearch-toolchain`) into your agent tool; see [Install as an agent plugin](../../README.md#install-as-an-agent-plugin) for the Claude Code, Codex / ChatGPT, Grok Build and Mistral Vibe commands.

- The Claude Code and Mistral Vibe plugins run a session-start hook (`scripts/claude-plugin-session-start`, `scripts/vibe-plugin-session-start`). When `jobtracker` is not on `PATH` it creates a virtual environment in the plugin data directory (`CLAUDE_PLUGIN_DATA` / `PLUGIN_DATA`, else `~/.cache/jobsearch-plugin`) with the first Python 3.10 or newer, installs the plugin with the `postgres` and `supabase` extras (plain install if they fail) and makes the CLI available: Claude through `PATH`, Vibe as additional context. It reinstalls when the plugin version changes and never blocks a session.
- Codex / ChatGPT and Grok Build have no installing hook; install the CLI as above (`pip install ./jobsearch-toolchain`).
- Create the data workspace with the `jobsearch-setup` skill or `jobtracker init --root <dir> --workspace` and keep it in a private repository.
