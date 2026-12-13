---
name: hermind-setup
description: Use when asked to install Hermind. Asks where first.
---

# Hermind setup

The user said something like "install / deploy / set up / upgrade Hermind (the memory tool)". Do not install anything yet:
Hermind can go to a Hermes profile (CLI, desktop and gateway share one install, which belongs on the machine where the agent runs), to a command-line agent or a desktop app/IDE through MCP, or several, and the right answer depends on the user.

1. Find a `v1.1.2` checkout (`hermind_cli.py` next to `AGENTS.md`) or use
   `git clone --branch v1.1.2 https://github.com/fungane/hermind.git` and `cd hermind`. The Hermes installer needs the
   full checkout. An existing local wheel can supply the MCP server and CLI. If the needed source is missing, ask where
   to find it.
2. Run `python3 hermind_cli.py questions --json` from the checkout root, or `hermind questions --json` from an installed
   wheel. It lists the questions to ask, with choices taken from this machine
   (Hermes profiles and their versions, detected agents). Skip a question whose `when` does not match earlier answers.
3. Ask them in ONE question form (your clarify/ask tool), with the choices as options. Do not write the questions as prose.
   A profile belongs to a person: offer only profiles that exist, preselect nothing the user did not name.
4. Build the plan from the answers and show it without applying:
   - Hermes: `python3 hermind_cli.py install-hermes --profile NAME --dry-run --json` (omit `--profile` for default).
     The installer checks a copy of the selected database, including a custom `db_path`. An incompatible database or
     unverifiable location stops plugin replacement. Use the Hermes Python environment if PyYAML is unavailable.
   - MCP: `python3 hermind_cli.py config CLIENT --source checkout [--db-from-profile NAME] [--write] --json`. From a
     locally installed wheel use `hermind config CLIENT --source pipx --json`. Use `--source git` for the `uvx` route
     pinned to `v1.1.2`. Save the previous client entry. If the notes are on
     another machine than the agent (answer `shared-remote`): `config CLIENT --remote USER@HOST --remote-hermes-profile NAME`, after checking `ssh -o BatchMode=yes USER@HOST true`. Offer the locked key first (`authorize-key`, then `config ... --restricted`: see "Notes on another machine" in AGENTS.md); the user pastes the printed line into authorized_keys, you never edit it;
     `apply` in the output says whether to run a command, edit a file at `where`, or paste into the app's MCP screen.
5. Ask once: apply this plan? (yes / change something / cancel). Only on yes, run the real commands.
6. Run `selftest --json` and tell the user what to restart. Keep the exact printed rollback command and use the same
   profile or `--hermes-home` for its preview and apply. Plugin rollback keeps the live database. Restore a verified
   database backup separately if data restoration is needed. For MCP, restore or remove the client entry. Revert an
   optional Claude Code hook separately as described in `AGENTS.md`.

Never: touch a profile the user did not name, enable encryption or the LLM layers unasked, or mark an untested
client as working.
