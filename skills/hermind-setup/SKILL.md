---
name: hermind-setup
description: Use when asked to install, connect or upgrade Hermind.
---

# Hermind setup

Use the [installation runbook](https://github.com/fungane/hermind/blob/v1.1.4/AGENTS.md) for the detailed steps. Prefer `AGENTS.md` next to `hermind_cli.py` in the matching local v1.1.4 checkout. If you cannot access the instructions needed for the chosen route, report the missing prerequisite rather than guessing.

1. Identify the authorised host, profile or MCP client, existing database and requested access. A remote Hermes gateway needs the plugin on the agent host. The plugin requires the checkout. An existing local wheel suffices for MCP and its CLI.
2. From the checkout run `python3 hermind_cli.py doctor --json`. Use `python3 hermind_cli.py questions --json` only for missing decisions. From a wheel use `hermind` instead. Offer only applicable choices. Do not select another person's profile.
3. Preview Hermes with `python3 hermind_cli.py install-hermes --dry-run --json` for the default profile, or add `--profile NAME` for the named one. Stop on `skipped: true`, an error or a target mismatch. A nonblank configuration requires PyYAML. For MCP, preview `python3 hermind_cli.py config CLIENT --source checkout --json` or `hermind config CLIENT --source pipx --json`. Preserve the previous entry.
4. Show the plan. Obtain approval before applying it. Never restart anything yourself. Do not enable writes, hooks, semantic search, model calls or encryption by default. Use the runbook for remote access or upgrades.
5. Run `selftest --json` with the selected CLI. Its database is temporary. Report installation, activation, client access and automatic recall separately. Give the user the required restart and rollback steps. Retain the current database when rolling back the program.
