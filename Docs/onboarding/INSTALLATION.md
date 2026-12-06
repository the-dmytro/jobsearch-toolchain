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
