# Triage playbooks

Each playbook reads the workspace profile and config; it carries no personal criteria.

- Job boards from the configured providers: [UA_JOBBOARDS_TRIAGE.md](../../../Docs/playbooks/UA_JOBBOARDS_TRIAGE.md)
- Upwork projects: [UPWORK_EVALUATOR.md](../../../Docs/playbooks/UPWORK_EVALUATOR.md)
- LinkedIn job alerts: [linkedin_job_triage_instruction.md](../../../Docs/playbooks/linkedin_job_triage_instruction.md)
- Mail-based streams: use the `jobsearch-mail` skill.

If a playbook mentions `.venv/bin/python -m jobtracker`, use `jobtracker ... --root "<workspace>"` instead.
