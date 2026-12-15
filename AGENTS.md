# Install Hermind for a user

Use this runbook when the user asks you to install, connect or upgrade Hermind. Reading the repository is not a request to install it. If the user only wants advice, stop after explaining the relevant route.

## Boundaries

- Preview first. Show the plan and obtain approval before changing settings or installing anything. Never restart a gateway, desktop app or client on the user's behalf.
- Work only on the named host and authorised profiles. Never read, copy or merge another person's notes. One database per person; profiles do not isolate people who share an OS account.
- Leave MCP writes, hooks, local models and external model calls off unless requested. Treat encryption as a separate task. Do not change transport or installation target to make a failed check pass.
- On failure, stop the affected operation. Report the failed step, exit status, relevant error and what changed. Remove private values from any shared report. Never paste a database, notes, keys or raw logs into an issue.

## 1. Identify the target

Use Python 3.10+ in the full v1.1.4 checkout for Hermes. Run checkout commands from the repository root. For MCP only, an existing 1.1.4 wheel also works: use `hermind` in place of `python3 hermind_cli.py`. Do not use a wheel to install the plugin or the setup skill.

```bash
python3 hermind_cli.py doctor --json
```

Check the version, host, relevant profile, previous provider, expected database and `problems`. Treat detected software as evidence of availability, not permission to install. If the user connects to a remote Hermes gateway, install on the gateway host, not necessarily on the desktop.

If the target is unclear, use `python3 hermind_cli.py questions --json`. Respect `when` dependencies. Group independent unanswered questions in one form if available. For MCP, establish the client, whether it should share a specific database and whether writes are wanted. Preserve existing entries.

## 2. Preview the chosen route

### Hermes plugin

Use the Hermes Python environment. A nonblank `config.yaml` needs PyYAML for preview, apply and rollback. For a named profile, add `--profile NAME` throughout. For a custom home use `--hermes-home DIR` consistently. Before upgrading, follow [Upgrades and downgrades](docs/setup.md#upgrades-and-downgrades).

```bash
python3 hermind_cli.py install-hermes --dry-run --json
```

| Result | Action |
|---|---|
| `skipped: true` even if `ok: true` | Stop. No installation occurred. Verify the Hermes location. Do not switch the provider or silently choose MCP. |
| Error, unknown database, profile mismatch or incompatible format | Stop before replacing anything. Never create a blank database as a workaround. |
| Correct target, `ok: true`, not skipped | Show the plan, including backup and rollback options. Wait for approval. |

After approval, repeat the same command without `--dry-run`. Check `ok`, `verify.files_identical` and, when a database copy was tested, `verify.opens_database_copy`. Keep the exact `rollback` command when present.

On first use, activation is separate: record the previous provider. The user runs `hermes config set memory.provider hermind` (named profile: `hermes -p NAME config set memory.provider hermind`) or explicitly authorises you to do it. Ask the user to restart the gateway and desktop app. Report **installed, activation unverified** until it is checked.

### MCP client

```bash
python3 hermind_cli.py config --list --json
python3 hermind_cli.py config claude-code --source checkout --json
```

Use the selected client name. For an installed wheel, use `hermind config CLIENT --source pipx --json` with `hermind-mcp` on the client's `PATH`. `--source git` requires the corresponding public tag. A checkout entry depends on the checkout and Python paths remaining available.

- Preserve the previous entry. Show `snippet`, `where` and `apply` privately. After approval merge the settings or follow the command or UI route. Never replace unrelated entries. The Codex CLI, Codex IDE extension and ChatGPT desktop app share `~/.codex/config.toml`.
- Select the intended database and scope. For shared local notes, use `--db-from-profile NAME` only for an authorised profile. MCP defaults to a separate database and read-only tools. [Client details and review settings](docs/setup.md#mcp-clients)
- Add `--write` only with permission. Risky writes can be held for review. Do not confirm them yourself or use `--trust-writes` as a workaround. Ask the user to restart the client.

### Notes on another machine

Use the [remote setup guide](docs/setup.md#notes-on-another-machine-over-ssh) only if remote access is part of the request. Prefer a restricted key. The user manages authorised keys and transfers private keys; never print private keys or edit `authorized_keys`. With `--restricted`, the key fixes the database and write mode. Test the intended MCP connection, not just an ordinary SSH login.

### Automatic recall in Claude Code

MCP alone is on demand. If the user requests the [optional hook](docs/setup.md#automatic-recall-in-claude-code), preview it separately, show the target settings and obtain approval. The hook installer’s `--write` applies the hook configuration; this is not permission to grant MCP note writes. Retain its backup.

## 3. Verify and report

```bash
python3 hermind_cli.py selftest --json
```

Report these results separately:

| Claim | Minimum evidence |
|---|---|
| MCP self-test passed | `ok: true` on the disposable database. This does not verify a client connection. |
| Installed or configured | Installer checks succeeded or the intended client entry was read back. Merely printing a snippet is not enough. |
| Active | After the user's restart, verify the running provider or the named client's tool list. For Hermes check for `Memory provider 'hermind' activated` and subsequent errors. |
| Reads the intended database | In a new conversation, search for an authorised fictional test note and verify its ID and text with `memory_get`. If unavailable, report this check as unverified. |
| Automatic recall observed | The host supplied the relevant note on an ordinary prompt without an explicit search. A correct answer alone is not proof. |

Use the [client evidence table](docs/setup.md#what-was-tested). A documented setup example is not a tested integration. Report what changed, what remains off, the user's remaining action and the rollback path. Keep private details in the user's own session.

## 4. Optional features and rollback

- [Semantic search](docs/setup.md#semantic-search): only when requested. Preview `python3 hermind_cli.py setup-vectors balanced --dry-run --json` and report `download_mb`, `ram_while_awake` and `home` before approval. Not available on Windows.
- [Hermes rollback](docs/setup.md#hermes-plugin): preview the exact printed rollback command with `--dry-run --json` using the same target. Do not restore an old database to reverse a program change. For a first installation, switch back to the prior provider only with approval.
- [MCP removal](docs/import-export.md#uninstall): restore the prior entry. Revert any hook separately. Leave notes in place.
- [Safe diagnostics](docs/privacy.md#sharing-output-safely): use `python3 hermind_cli.py doctor --share` and inspect the result before sharing.
