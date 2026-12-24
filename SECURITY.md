# Security

- API keys only in `.env` (git-ignored) or the host's secret store; never in code or commits.
- The demo uses synthetic data only. Do not load real customer data into a public deployment.
- Agent tools are read-only at the database driver level.
- Report a vulnerability by opening a private security advisory on the repository.
