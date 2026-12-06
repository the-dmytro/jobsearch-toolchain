---
name: jobsearch-mail
description: Set up Gmail labels and filters for job-search mail and process job alerts and responses through whatever mail access the agent has (Gmail connector or MCP if present, else IMAP via jobtracker). Use when the user wants job email routed, alerts parsed, or recruiter and interview responses tracked.
---

# jobsearch-mail

## Workspace first

Resolve the private data workspace: the `--root` the user gave, else `$JOBSEARCH_WORKSPACE`, else the current directory if it contains `.jobsearch-workspace.toml`. If none resolves, offer the `jobsearch-setup` skill. Run every CLI command as `jobtracker <cmd> --root "<workspace>"`. Never write inside the plugin's own folder. If `jobtracker` is not on PATH, the plugin's startup hook installs it, or run `pip install "git+https://github.com/the-dmytro/jobsearch-toolchain"`.

1. Labels and filters: guide the user through [the Gmail setup guide](../../Docs/playbooks/GMAIL_JOB_EMAIL_SETUP.md). Ask for the report address instead of assuming one. Never mark mail read or delete it.
2. Pick the mail access, in this order of what exists, and tell the user which:
   - a Gmail connector or MCP available to you: search by the label or the exact query Gmail generated for the label;
   - otherwise IMAP through the toolchain, configured per [EMAIL.md](../../Docs/onboarding/EMAIL.md): `jobtracker discover-mail-folders --root "<workspace>"`, then `jobtracker fetch-mail-folder --provider <provider> --limit 20 --root "<workspace>"`.
   Use only the configured access; do not switch to another mailbox if one fails.
3. Process each stream: alerts (LinkedIn, Upwork, other) into candidates via the parsers (`jobtracker parse-upwork-alerts`) and the triage playbooks in the `jobsearch-run` skill; responses (company, recruiter, interview, rejection, offer) update the matching opportunity in the configured store through validated payloads.
4. Interview invites may feed the optional calendar: [CALENDAR.md](../../Docs/onboarding/CALENDAR.md).
5. Sending mail (`send-email`) needs explicit user approval each time. Distinguish drafted, sent and verified.

Credentials for IMAP/SMTP go only in the ignored `.env`.

## Guardrails

- Ask for personal facts; never invent them. They go only to ignored `profile/` files in the workspace.
- Secrets live only in the ignored `.env`; never in TOML, output, logs, commits or prompts.
- Use only the store named in `[store]` and, for a shared database, only the connector in `JOBTRACKER_STORE_CONNECTOR`. No fallback to another store or connector; a failed write is an error.
- Validate automation payloads (`jobtracker validate-payload`) before storing them.
- Never infer the database provider from the protocol (PostgreSQL is not Supabase).
- Files in `<workspace>/customization/` override plugin defaults for that item only.
