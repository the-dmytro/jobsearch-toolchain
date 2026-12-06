# Customization

Files here override the defaults shipped with the `jobsearch` plugin. Agents read this folder before the
plugin's own defaults.

- `agents/`: replacement or additional agent definitions.
- `prompts/`: prompt fragments (tone, ranking criteria, report wording).
- `templates/`: output templates (cover letters, reports, notifications).

Keep each override small and name it like the default it replaces. Personal facts belong in `profile/`,
not here, and credentials never belong in this repository.
