# Optional CRM and analytics

The CRM is an optional Next.js UI over the PostgreSQL schema and analytics views. It lives in its own repository: [jobsearch-crm](https://github.com/the-dmytro/jobsearch-crm).

The Python core and SQLite workflow do not need it. The CRM needs Node.js 20, hosted Supabase Auth, and the schema owned by this repository: apply the migrations with `jobtracker migrate` first. Its compatibility with the schema is pinned in its `schema-compat.json`.

Setup guide: [jobsearch-crm docs/SETUP.md](https://github.com/the-dmytro/jobsearch-crm/blob/main/docs/SETUP.md).

For the tables and views it reads, see the [ERD](../DB/ERD.md).
