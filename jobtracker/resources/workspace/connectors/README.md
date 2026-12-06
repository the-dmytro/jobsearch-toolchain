# Workspace connectors

Out-of-tree connectors for this workspace. Install them into the toolchain environment with:

```bash
pip install -e connectors
```

Register each connector under the matching `jobtracker.*` entry-point group in `pyproject.toml`
(sources, mail parsers/inboxes/senders, stores, database connectors, notifiers, calendars) and select it in
`config/jobsearch.toml`. Contracts: https://github.com/the-dmytro/jobsearch-toolchain/tree/main/Docs/contracts
