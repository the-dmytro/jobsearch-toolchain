# v0.3 release checklist

## Contracts and tree

- [ ] Version, changelog, upgrade guide, schemas, examples, and connector fixtures agree.
- [ ] No conflict markers, unsupported APIs, personal facts, secrets, filled profiles, generated config, output, reports, or local databases are tracked.
- [ ] `python3 scripts/scan_pii.py` passes on the candidate tree and staged changes.
- [ ] Every reachable public branch/tag is enumerated and scanned before publication.

## Python

- [ ] Ruff check and format check pass.
- [ ] Full unittest suite passes with ResourceWarning treated as errors.
- [ ] Coverage is at least 85 percent across deterministic `jobtracker` modules except `__main__.py`.
- [ ] Contract, plugin fixture, docs-integrity, and fresh-clone acceptance tests pass.
- [ ] Wheel test passes: `pip wheel . --no-deps`, install in a clean venv, then `init --root`, `doctor --skip-network` and `benchmark-sources` in an empty folder (`tests/test_wheel_install.py`).
- [ ] The wheel contains `jobtracker/resources/**` and `jobtracker/fixtures/**`; `pyproject.toml` and `jobtracker.__version__` report the same version.
- [ ] CI passes on macOS/Linux for Python 3.10 and current 3.14.
- [ ] PostgreSQL 16 integration replay passes on Linux.

## Optional CRM

- [ ] If migrations changed, update and bump `schema-compat.json` in [jobsearch-crm](https://github.com/the-dmytro/jobsearch-crm) and check its schema-contract CI.

## Fresh clone

- [ ] Create venv and install from the clone (or the wheel).
- [ ] Run fixture benchmark.
- [ ] Run `init --root` into an empty folder, fill a neutral temporary private profile, and pass offline doctor.
- [ ] Persist the fixture pipeline twice to SQLite and verify idempotency.
- [ ] Replay the same payload to PostgreSQL in CI.
- [ ] Confirm private/generated paths remain ignored and absent from clone history.

## Publication and rollback

- [ ] Preserve the pre-rewrite history only in the private repository.
- [ ] Obtain explicit approval for orphan rewrite, force-update, legacy branch deletion, signed tag, ruleset, and private overlay reconstruction.
- [ ] Verify signed `v0.3.0`, protected `main`, required green CI, disabled force pushes, and disabled branch deletion.
- [ ] Document that rewriting reduces reachability but cannot clear third-party caches; use hosting support if required.
- [ ] With SQLite, keep retained JSON payload artifacts as the store-switch recovery boundary; with PostgreSQL, prune them only after `prune-local` verifies them.
