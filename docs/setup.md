# Setup

Decide where the notes should live before you install anything. The machine running the agent may not be the one showing its chat window.

- [First installation or trial](#install)
- [Upgrade or switch back to an older version](#upgrades-and-downgrades)
- [Hermes plugin settings and rollback](#hermes-plugin)
- [MCP clients](#mcp-clients) · [Tested configurations](#what-was-tested) · [Share a database](#one-memory-for-all-agents)
- [Claude Code recall hook](#automatic-recall-in-claude-code) · [Remote notes over SSH](#notes-on-another-machine-over-ssh)
- [Local semantic search](#semantic-search) · [Optional LLM tools](#optional-llm-tools)

## Install

| Goal | What you need | Default storage |
|---|---|---|
| Automatic recall and capture in Hermes | Hermes and the full [v1.1.4 checkout](../README.md#install) on the agent host | `~/.hermes/hermind.db` for the default profile |
| Search on demand from an MCP client | Checkout or an installed local wheel; no Hermes required | `$HERMIND_DB` or `~/.hermind/memory.db` |
| Check the program without connecting a client | Python 3.10+ and the checkout | Disposable database |

**Already have notes?** Check the profile, custom `db_path`, and any `--db` override first. A legacy `decision_memory.db` may still be in use. Do not create an empty database to fix missing notes. Follow [Upgrades and downgrades](#upgrades-and-downgrades) before replacing existing code.

Run checkout commands from the repository root. Below, `hermind` means the installed command; from the checkout use `python3 hermind_cli.py` instead. To delegate setup, give your agent [AGENTS.md](../AGENTS.md).

### Test the program first

```bash
python3 hermind_cli.py selftest --json
```

Look for `"ok": true`. This starts an MCP server on a temporary database, checks reading, writing and refusal of writes in read-only mode, and tests protocol negotiation. **It does not test the database, plugin or client you intend to use.**

### Try a note without a client

Run this from the repository root **only if `./example.db` does not exist**. It creates a separate SQLite file for three fictional Atlas notes. It does not connect to your agent or write to its default database.

```bash
python3 hermind_cli.py remember --db ./example.db --kind decision "Atlas uses PostgreSQL for orders" --keywords "orders database 訂單 資料庫"
python3 hermind_cli.py remember --db ./example.db --kind tech "Atlas caches product photos in Redis" --keywords "products photos 商品 圖片"
python3 hermind_cli.py remember --db ./example.db --kind decision "Atlas uses SQLite for reports" --keywords "reports database 報表 資料庫"
python3 hermind_cli.py search --db ./example.db "訂單用哪個資料庫？"
python3 hermind_cli.py search --db ./example.db "報表用哪個資料庫？"
python3 hermind_cli.py search --db ./example.db "Which database stores orders?"
python3 hermind_cli.py search --db ./example.db "Which database stores reports?"
```

| Question | First result in this example |
|---|---|
| `訂單用哪個資料庫？` · `Which database stores orders?` | `#1 [decision] Atlas uses PostgreSQL for orders` |
| `報表用哪個資料庫？` · `Which database stores reports?` | `#3 [decision] Atlas uses SQLite for reports` |

The CLI may also list weaker matches. The numbers identify notes, not their position in the list. The keywords include both languages. This is a test of keyword search, not automatic translation or a model's answer.

### First installation in Hermes

Use the Hermes Python environment. PyYAML is needed to check a non-empty profile configuration, including for a preview or rollback. For a named profile, add `--profile NAME` to both installer commands. For a custom home, use `--hermes-home DIR` consistently and run activation in the corresponding Hermes environment.

```bash
python3 hermind_cli.py install-hermes --dry-run --json
```

| Preview | Next step |
|---|---|
| `skipped: true`, even with `ok: true` | Nothing was installed. Verify the host and profile. If you want MCP instead, use the next section. |
| Error, unexpected location or incompatible database | Stop. Check the intended profile and database; do not redirect to a new file. |
| Correct target, `ok: true`, not skipped | Review the plan. If it matches your intent, apply it below. |

```bash
python3 hermind_cli.py install-hermes --json
```

Check `ok`, `verify.files_identical` and, if the installer found an existing database to test, `verify.opens_database_copy`. Keep any printed rollback command. Only after a successful installation, record the previous memory provider and activate Hermind with `hermes config set memory.provider hermind` for the default profile or `hermes -p NAME config set memory.provider hermind` for a named one. Restart the gateway and desktop app, then [verify the connection](#verify-the-connection).

### First connection over MCP

Choose **one** source. To use the checkout directly, replace `claude-code` with your client name as needed:

```bash
python3 hermind_cli.py config --list --json
python3 hermind_cli.py config claude-code --source checkout --json
```

If you already have a local wheel, install it in your chosen Python environment instead. Substitute the actual wheel path and ensure `hermind-mcp` is on the client's `PATH`:

```bash
python3 -m pip install --no-index ./hermind-1.1.4-py3-none-any.whl
hermind-mcp --version
hermind config claude-code --source pipx --json
```

Save the old client entry. Follow `apply` and `where` in the output to apply the generated `snippet`, then restart the client. Generating a snippet alone makes no connection. Access is read-only by default. See [MCP clients](#mcp-clients) before granting writes.

### Verify the connection

1. Check a known fictional note in the **intended** database. If writes are already allowed, you can ask the agent to save a test decision and give you its ID. Never enable writes solely to run this check.
2. In a new conversation, explicitly ask the agent to use `memory_search`, then `memory_get` for the matching ID. Confirm the text. With an empty read-only database, tool availability is all you can check until you have a known note.
3. To test automatic recall separately, start another conversation and ask about the decision without naming the tool. Check whether the host actually supplied the note. A correct answer alone does not identify the source. MCP alone does not run a per-prompt lookup.

If the check fails, start with [Recall](limitations.md#recall). `hermind doctor --json` inspects local setup; review `hermind doctor --share` before sharing diagnostics.

**Rename.** New Hermes-route databases are `hermind.db`. An existing `decision_memory.db` keeps being used; nothing is
renamed on its own. To rename, stop the agent, then `hermind rename-db` (dry run) and `hermind rename-db --apply`.

### Upgrades and downgrades

1.1.4 uses database format 6. Opening a supported older format upgrades it automatically when needed, after a checked
SQLite snapshot at `<db>.bak-v<N>-<time>-<n>`. The three newest are kept. If the snapshot fails, the upgrade stops.

1. Before changing versions, identify the live database, including any custom `db_path` or `--db`. Set `DB` to that file
   and `BACKUP_DIR` to a private destination. Keep the archive and any encryption key separately. Save any existing MCP
   client and hook entries along with the paths to the runtimes they use.

   ```bash
   python3 hermind/tools/backup.py --dest "$BACKUP_DIR" "$DB"
   ```

2. For Hermes, preview and run `install-hermes` from the local 1.1.4 checkout using the same profile or `--hermes-home`
   in both commands. Keep the printed `rollback` command. For MCP, generate the 1.1.4 entry with the command below
   from the checkout, or use `hermind config CLIENT --source pipx --db "$DB" --json` with an existing local 1.1.4 wheel
   installed. Carry over any tools, write settings, scope and key configuration you use. Restart the gateway and app
   or the MCP client and check the version and a known note in the intended database. [Local install commands](#install)

   ```bash
   python3 hermind_cli.py config CLIENT --source checkout --db "$DB" --json
   ```

3. Check that `hermind audit-db --help` (or `python3 hermind_cli.py audit-db --help` from the checkout) shows the warning
   about forgetting tracked sources. After upgrading and restarting Desktop, start a **new conversation** before
   forgetting. Resumed conversations can keep old tool descriptions. The tool warning guides the agent, and
   `memory_forget` can proceed without confirmation. Save unrelated edits in a separate note and verify the new ID and
   text first. [Before forgetting](privacy.md#forgetting-a-note)

4. For a downgrade, make a fresh snapshot of the **current** database and test the intended older runtime on a
   disposable copy in a private directory using the same driver and key. Set `CHECK_DB` to the disposable copy and run
   this from the older checkout. Verify the result against a known note. Older versions may resolve stale IDs
   differently or miss derived summaries on forget even if they can open format 6. Stay on 1.1.4 if the older version
   fails those checks or its forget behavior is insufficient.

   ```bash
   python3 hermind_cli.py search --db "$CHECK_DB" --json 'known search terms'
   ```

5. For Hermes, preview the exact printed rollback command with `--dry-run --json`, then apply it if the preflight
   succeeds. For MCP and the optional hook, restore the previous entries pointing at the verified older runtime. Restart
   the affected gateway, app or client and verify the version and database. Keep the current live database in place.
   An older archive can carry forgotten material and omit new changes and forget digests. [Hermes rollback commands](#hermes-plugin)

## MCP clients

`hermind-mcp` serves the notes over the Model Context Protocol (stdio), so any MCP client can search, and if you allow
it write, one shared database. It needs no Hermes and no network, and lexical search works out of the box. It speaks the
stateless 2026-07-28 revision (`server/discover`, per-request `_meta`, no `initialize`) and the older
`initialize`-based ones (2025-06-18, 2025-03-26, 2024-11-05).

**Read-only by default.** This restricts the tools a client can call, not filesystem access. Opening a database
can create it, upgrade an older schema or create SQLite sidecars. Do not point the server at an archive you need
to preserve. Use a verified copy in a writable private directory. A hook can return no context and still exit
successfully if it cannot open the database. Test a known note, not just the exit code.

Only `memory_search`, `memory_get`, `memory_list` and `memory_related` are listed (about 1.9 KB
of tool definitions). `--write` (or `HERMIND_MCP_WRITE=1`) also lists `memory_remember` and `memory_update` (about 2.8 KB):
notes are saved at once, and only risky ones (instruction-like text, personal data, pin requests, edits of pinned notes)
wait for `hermind review` (no `--db` needed: it finds this same `~/.hermind/memory.db` / `$HERMIND_DB` on its own;
if Hermes is also installed on this machine, its database comes first, so pass `--db ~/.hermind/memory.db`).
`memory_forget`, `memory_feedback`, `memory_review` and `memory_reflect` appear only when you
name them, and the ones that change notes need `--write` as well (`--write --tools search,get,remember,update,forget`).
Before calling `memory_forget`, tell the user that forgetting one tracked source deletes the entire generated summary,
even after a full replacement. Save and verify any unrelated fact they want to keep in a fresh standalone note first.
[Backup and independent save steps](privacy.md#forgetting-a-note)

Write tools are refused if a client calls them without `--write`. `--write` and `HERMIND_MCP_WRITE=1` are the same
switch. `hermind config` prints the environment form. Notes are screened as in the plugin (credentials are refused).

| Option | Env | Default |
|---|---|---|
| `--db FILE` | `HERMIND_DB` | `~/.hermind/memory.db` (created on first run) |
| `--agent NAME` | `HERMIND_AGENT` | the client's own name; stored as `source_session` `mcp:<name>` (provenance only, never a filter) |
| `--write` | `HERMIND_MCP_WRITE=1` | off |
| `--trust-writes` | `HERMIND_MCP_TRUST_WRITES=1` | off: risky agent notes wait for your review |
| `--review-all` | `HERMIND_MCP_REVIEW_ALL=1` | off: holds every agent note for review |
| `--core-chars N` | `HERMIND_CORE_CHARS` | `1200`; characters of core notes put into the server instructions, `0` = off |
| `--tools a,b` | `HERMIND_MCP_TOOLS` | `search,get,list,related` (+ `remember,update` with `--write`) |
| `--scope NAME` | `HERMIND_SCOPE` | `default`; reads also see `shared`; `*` reads every scope |
| `--config FILE.json` | `HERMIND_CONFIG` | none; plugin-style options (`llm`, `vectors`, `search_weights`...), all off unless set |

Generate a client entry from the local 1.1.4 checkout with
`python3 hermind_cli.py config CLIENT --source checkout --json`. From an installed wheel, use
`hermind config CLIENT --source pipx --json` with `hermind-mcp` on the client's `PATH`. Use `config --list` to see client
names. Add `--write`, `--db FILE`, or `--db-from-profile NAME` as needed. The Git-backed examples below and
`--source git` (the `config` default) use `uvx` with the `v1.1.4` tag. Desktop apps often start with a different `PATH`.
If a server fails to start, use the full executable path.

### Claude Code

```bash
claude mcp add hermind -- uvx --from git+https://github.com/fungane/hermind@v1.1.4 hermind-mcp
claude mcp add hermind-rw -e HERMIND_MCP_WRITE=1 -- uvx --from git+https://github.com/fungane/hermind@v1.1.4 hermind-mcp
```

In `claude -p` (non-interactive) the tools must be allowed first, for example
`--allowedTools "mcp__hermind__memory_search,mcp__hermind__memory_get"`. The desktop app's Code tab uses the same engine and
settings.

### DeepSeek Harness (dsh)

`@deepseek-ai/dsh` is a release candidate and its maker marks it as subject to incompatible changes. Its MCP client starts a
stdio server from a Cordis patch. Put this in a patch file and start with `dsh web --patch /path/to/hermind.cordis.yml` (or
merge it into `$DSH_HOME/cordis.patch.yml`; restart `dsh web` after editing):

```yaml
- insert:
    - id: mcp-hermind
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: hermind
        transport: stdio
        command: uvx
        args: ['--from', 'git+https://github.com/fungane/hermind@v1.1.4', 'hermind-mcp']
        env:
          HERMIND_DB: /home/you/.hermind/memory.db
        toolCallTimeoutMs: 30000
```

Tools appear as `mcp__hermind__memory_search` and so on. Server `instructions` are added to the system prompt, so the core
block reaches the model. DSH removes credential-looking and `DSH_*` variables before starting the child (`HERMIND_*` and
`PATH` pass through) and starts a probe process before the serving one; both are harmless for a read-only server.

### Other clients

Most clients use this `mcpServers` shape (add `"--write"` to `args` to allow writing):

```json
{
  "mcpServers": {
    "hermind": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"],
      "env": { "HERMIND_DB": "/home/you/.hermind/memory.db" }
    }
  }
}
```

| Client | Where it goes |
|---|---|
| **Cursor** | `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project) |
| **Cline** | `cline_mcp_settings.json`: in the IDE extension use the MCP Servers icon, then *Configure MCP Servers*; the CLI keeps it at `~/.cline/data/settings/cline_mcp_settings.json` |
| **Antigravity CLI** (`agy`, Google's replacement for Gemini CLI) | `~/.gemini/config/mcp_config.json` (all projects) or `.agents/mcp_config.json` (one project), under `mcpServers`; separate from `settings.json`. Its App and IDE use the same format, but their global path was not checked |
| **Gemini CLI** (legacy; no longer served for Google AI Pro/Ultra and free accounts since 2026-06-18; API-key and Code Assist Standard/Enterprise users can keep it) | `~/.gemini/settings.json`, under `mcpServers` |
| **Claude Desktop** (chat app, not Claude Code) | `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows); restart the app. The app's own route for packaged servers is Settings → Extensions (`.mcpb` files); the config-file route was not re-checked on the newest build |
| **Codex / ChatGPT desktop app** (CLI, IDE extension and the desktop app share one file) | `~/.codex/config.toml` (TOML, below) or `codex mcp add hermind -- uvx --from git+https://github.com/fungane/hermind@v1.1.4 hermind-mcp` |
| **Windsurf** (now Devin Desktop) | `~/.config/devin/mcp_config.json` (older versions: `~/.codeium/windsurf/mcp_config.json`) |
| **Qwen Code** | `mcpServers` in `settings.json`, or `qwen mcp add` |
| **Amp** | `amp.mcpServers` in `~/.config/amp/settings.json` (same `command` / `args` / `env` fields) |
| **Goose** | `goose configure` → *Add Extension* → *Command-line Extension*, with `uvx` as the command and the arguments above |
| **WorkBuddy** (Tencent) | `~/.workbuddy/mcp.json` (user) or `<project>/.workbuddy/mcp.json`, `mcpServers` shape; or Plugins → MCP Servers → *Configure MCP* in the app |
| **CodeBuddy** (Tencent) | `~/.codebuddy/mcp.json` (global) or `.mcp.json` in the project, `mcpServers` shape |
| **Kiro** (IDE and Kiro CLI) | `~/.kiro/settings/mcp.json` (user) or `.kiro/settings/mcp.json` (workspace), `mcpServers` shape; the CLI also has `kiro-cli mcp add` |
| **Trae** | Settings → MCP → Add → manual (raw JSON), paste the `mcpServers` JSON; for one project, `.trae/mcp.json` |
| **Warp** | Settings → Agents → MCP servers → *Add*, paste the `mcpServers` JSON |
| **Cherry Studio** (version 2) | Settings → MCP → MCP Servers → Add → *Import from JSON*, paste the `mcpServers` JSON |
| **LobeChat** (desktop app; the self-hosted web version only reaches remote servers) | Settings → MCP plugins, a stdio server with `uvx` as the command |
| **OpenClaw** | `mcp.servers.hermind` in `openclaw.json` (`command`, `args`), or `openclaw mcp set` |

Orca runs Claude Code, Codex and other agents side by side in git worktrees. It is not an MCP client itself: set Hermind
up in the agent you launch inside it. Any app with an "add MCP server" screen that asks for command, args and env wants the
shape above.

These clients use a different shape:

```jsonc
// VS Code / GitHub Copilot: .vscode/mcp.json (workspace) or your user profile
{ "servers": { "hermind": { "type": "stdio", "command": "uvx",
    "args": ["--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"] } } }

// Zed: settings.json
{ "context_servers": { "hermind": { "command": "uvx",
    "args": ["--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"], "env": {} } } }

// OpenCode: opencode.json or opencode.jsonc (command is one array, env is called "environment");
// `opencode mcp add` writes the same block
{ "mcp": { "hermind": { "type": "local",
    "command": ["uvx", "--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"],
    "environment": { "HERMIND_DB": "/home/you/.hermind/memory.db" } } } }
```

```json5
// OpenClaw: openclaw.json
{ mcp: { servers: { hermind: { command: "uvx",
    args: ["--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"] } } } }
```

```yaml
# Continue: .continue/mcpServers/hermind.yaml (agent mode only). Continue is no longer maintained
# (final release 2.0.0); the snippet is for people who still run it.
name: Hermind
version: 0.0.1
schema: v1
mcpServers:
  - name: hermind
    command: uvx
    args: ["--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"]
```

```toml
# Codex / ChatGPT desktop app: ~/.codex/config.toml
[mcp_servers.hermind]
command = "uvx"
args = ["--from", "git+https://github.com/fungane/hermind@v1.1.4", "hermind-mcp"]

[mcp_servers.hermind.env]
HERMIND_DB = "/home/you/.hermind/memory.db"
```

### What was tested

| Tested | How |
|---|---|
| Claude Code | The server definition was run with `claude -p --mcp-config ... --strict-mcp-config` and a real search; the `claude mcp add` command itself was not run |
| The protocol | The official MCP TypeScript SDK (`@modelcontextprotocol/client` 2.2.0, the SDK DeepSeek Harness's MCP client depends on) connected over stdio in all three negotiation modes: legacy (`initialize`, 2025-06-18), auto (probes `server/discover`, negotiated 2026-07-28) and pinned to 2026-07-28. Each time the instructions with the core block arrived, four tools were listed, a search returned notes and a write call was refused |
| ssh | A real `sshd` on localhost (see below); not across the internet and not from Windows |

Every other client snippet follows that client's documentation and has not been run. The DSH YAML comes from its docs and a
user-reported working configuration; it was not run through `dsh`. If one of these works or fails for you, the client-report
issue form is how it moves from "untested" to "tested".

### One memory for all agents

On a fresh install without overrides, the default Hermes profile and standalone MCP do not share notes. Check the active paths before changing either client. [繁體中文圖解](assets/databases.zh-TW.svg)

<p align="center"><img src="assets/databases.svg" width="640" alt="Fresh default Hermes profile: ~/.hermes/hermind.db. Standalone MCP: ~/.hermind/memory.db. For sharing, use the same SQLite file and compatible scopes."></p>

Every process opens the same SQLite file (WAL mode, 5 s busy timeout), so point them all at one `HERMIND_DB`. To share notes
with the Hermes plugin, use the plugin's database (default `~/.hermes/hermind.db`) or `--db-from-profile NAME`. The plugin
reads and writes the `scope` it is configured with (`default` unless you set `plugins.hermind.scope`, which may contain
`{profile}`) and also sees `shared`. Run the MCP server with the same `--scope`: a note in another scope is invisible to
search, list, related and get-by-id. An edit checks every ID in the merge chain against those scopes. Forgetting is
refused if any note removed or restored by the operation is outside those scopes. `*` sees every scope in the file.
Use a separate database for each person. Scopes group notes within a database.

### Limits of the MCP server

- Tools only: the agent has to call `memory_search` itself; there is no automatic recall and no hook (but see
  [Automatic recall in Claude Code](#automatic-recall-in-claude-code)).
- Every session gets a short core block (your pinned notes and most trusted preferences, fenced as data) in the server
  `instructions`. Clients that put server instructions into the system prompt start knowing it; Claude Code does (checked),
  others are untested. The default is 1,200 characters because Claude Code caps server instructions at about 2 KB.
- Auto-capture, consolidation at session start and the nightly tools are not run by the server. Expired notes are purged
  and new notes consolidated once, before the first write call.
- Recalled notes are returned as plain text for the agent to read, never executed; results are capped at about 20,000
  characters.

### Notes on another machine (over ssh)

An MCP client reads a database file, so it must run where the file is. When Hermes and its notes live on a server and you
use an agent on your own computer, let the client start the server over ssh instead of opening a port:

```bash
hermind config chatgpt-desktop --remote me@203.0.113.7 --remote-hermes-profile default
```

The printed entry is `ssh -T -o BatchMode=yes me@203.0.113.7 'env HERMIND_DB=... python3 ~/hermind/hermind/hermind_mcp.py'`. It
needs a key that logs in without a password and a Hermind checkout on the server (`--remote-checkout`, default
`~/hermind`). Nothing listens on the network and nothing new runs on the server between sessions.

**A key that can only run Hermind (recommended).** Do not hand an agent your login key. On the machine that holds the
notes:

```bash
hermind authorize-key --generate ~/.ssh/hermind_mcp --profile default
```

It prints one line for `~/.ssh/authorized_keys`, `restrict,command="python3 .../hermind_mcp.py --db ..." ssh-ed25519 ...`.
With it the key cannot open a shell, forward ports or run any other command, and it is read-only unless you add `--write`.
Copy the private key to the other machine and use `hermind config CLIENT --remote USER@HOST --restricted --ssh-key FILE`.
Checked against a real `sshd` on localhost: reading works, the client's own command is ignored, writes are refused, remote
port forwarding is refused. Hermind prints the line and never edits `authorized_keys` itself.

**Not supported:** two-way merging of two databases, and an HTTP MCP server (it would need its own authentication). Never
sync the database file itself with Syncthing or Dropbox: SQLite's `-wal` file makes that unsafe. Use
[`hermind/tools/backup.py`](import-export.md#backup).

### Automatic recall in Claude Code

An MCP server only answers when the agent decides to ask. Claude Code can also run a command before every prompt, and
Hermind uses that to look the prompt up for you and hand the model the matching notes. From the local checkout, run

```bash
python3 hermind_cli.py install-hook --source checkout            # previews the change and runs the hook once
python3 hermind_cli.py install-hook --source checkout --write    # applies it after backing up settings.json
```

From an installed wheel, use `hermind install-hook --source pipx` with `hermind-hook` on Claude Code's `PATH` and add
`--write` to apply it. The `--source git` route uses `uvx` with the `v1.1.4` tag.
Without `--db` the hook reads the MCP server's database (`~/.hermind/memory.db`). Use `--db FILE` or
`--db-from-profile NAME` to select another database. Restart Claude Code after applying. To undo, use the same command
with `--remove --write`. If you used `--settings FILE`, pass the same file again.
To go back to a previous hook, restore its entry from the saved settings backup and keep any other settings changes.

- Runs `hermind_hook.py` on every `UserPromptSubmit`, usually in 0.1 to 0.3 s, read-only: it writes nothing, not even usage
  counts.
- Same rules as the Hermes plugin: filler prompts (`ok`, `thanks`), slash commands and prompts with no topic get nothing;
  the result is capped at about 1,200 characters; notes are fenced as data and each gets up to 200 characters.
- Text inside `<private>...</private>` is never searched.
- Never blocks and never fails a prompt: with no database, bad input or any error it prints nothing and exits 0.
  `HERMIND_HOOK=off` turns it off; `HERMIND_HOOK_DEBUG=1` prints the reason on stderr.
- Lexical search only: starting the semantic worker on every prompt would add about a second.

Checked with the real Claude Code CLI (tools off): without the hook the model said it did not know; with the hook it
answered from the recalled note. Other agents with a similar hook (Codex has a `UserPromptSubmit` hook that can return
`additionalContext`; Antigravity CLI has `PreInvocation`; Cline) could call the same command, but that is untested.

## Hermes plugin

The base setup needs Hermes with the memory-provider plugin API. Install, dry run, `hermind/tools/deploy.sh`, and rollback
use `plugins.hermind.db_path` from the selected profile's `config.yaml`, with the older `plugins.decision-memory` settings
as a fallback. An unset path or the literal `$HERMES_HOME/hermind.db` uses `hermind.db` by default and falls back to
`decision_memory.db` if it is the only one present. Other custom paths take precedence over this fallback.

Use an absolute path or a path such as `$HERMES_HOME/data/memory.db` or `${HERMES_HOME}/data/memory.db`. The database must
live outside the replaceable plugin directory. For a nonblank `config.yaml`, run the installer with PyYAML available, for
example in the Hermes Python environment. If the location cannot be verified, the operation stops before replacement.

The installer checks a snapshot of the selected database with candidate code. Supported older formats can be upgraded on
that copy. An unknown, incompatible or unreadable format stops the operation before replacement. Applying an install also
archives the checked snapshot. [Install](#install)

Automatic rollback uses the timestamp in recognized backup names, not the version string. If the latest time is
ambiguous, choose an exact verified path. Rolling back the plugin does not restore the database. Old code may
interpret merged history differently; verify affected notes by ID before editing them.

On an upgrade, keep the printed `rollback` command and its exact plugin backup path. Preview and run the whole-plugin
rollback from the local 1.1.4 checkout using the same profile as the install:

```bash
python3 hermind_cli.py install-hermes --profile NAME --rollback 'BACKUP_DIR' --dry-run --json
python3 hermind_cli.py install-hermes --profile NAME --rollback 'BACKUP_DIR' --json
```

Replace `BACKUP_DIR` with the reported path. Use `--hermes-home DIR` if you installed that way, or omit the profile
option if you used the default. Check `ok` and `restored_version`, then restart the Hermes gateway and desktop app.
Rollback checks the current database on a copy and retains the live database. If the earlier plugin cannot open the live
format, keep the current plugin until you have a compatible recovery plan. Restore a verified database backup separately
only if you need its data state. For a first install with no previous Hermind plugin, restore the prior `memory.provider`
setting instead. [Backup restoration](import-export.md#restore-a-database-backup)

For MCP, restore the previous client entry or remove the Hermind entry and restart the client. If the entry uses a
checkout or an installed command, make sure it points to the intended previous version before restarting. For an optional
Claude Code hook, revert the hook entry separately. [Hook setup](#automatic-recall-in-claude-code)

### Coming from Hindsight

Hindsight is a memory service for Hermes. Two scripts move a bank's facts and observations into a new Hermind database;
both are read-only on the Hindsight side and never delete anything there:

```bash
python3 hermind/tools/export_hindsight.py BANK bank.json [--url URL]   # default: the local API on port 9177; GET requests only
python3 hermind/import_hindsight.py bank.json NEW.db      # NEW.db is overwritten: never point it at a database you use
```

Entities and the graph are rebuilt, near-duplicates are merged (nothing is deleted), and kinds are guessed from the text.
Check the result with `hermind search --db NEW.db ...`, then set `db_path` to it, or merge notes in with
[`hermind export` and `hermind import`](import-export.md). To go back, set `memory.provider` to the previous provider.

### Tools the agent gets

`memory_remember` · `memory_search` (optional `queries` rewrites, filters, `detail=brief|more`, `as_of`) · `memory_get` ·
`memory_reflect` · `memory_related` (`mode="timeline"`, `as_of`) · `memory_update` · `memory_feedback` · `memory_forget` ·
`memory_list` · `memory_review` (list, confirm, reject, restore LLM-extracted notes). `memory_remember` takes `valid_from`
and `valid_to`. The system-prompt block tells the model to store 5 to 10 alternative phrasings with each note, to pass one or
two rewrites when a question is casual, and to open results with `memory_get`.

For an edit, open the current note first. Pass the complete replacement in `memory_update.content`, including any
unchanged details. Omit `keywords` to keep the current keywords. Check `updated` and any `review` status, then use the
returned `id` for later calls. An edit through a visible merged ID can return a different, canonical ID. `memory_get`
shows linked history. `memory_search(as_of=...)` and `memory_related(mode="timeline", as_of=...)` can read the version
valid on a given date.

Before calling `memory_forget`, tell the user that forgetting one tracked source deletes the entire generated summary,
even after a full replacement. Save and verify any unrelated fact they want to keep in a fresh standalone note first.
[Backup and independent save steps](privacy.md#forgetting-a-note)

### Settings

Set under `plugins.hermind` in the profile's `config.yaml`, with `hermes config set plugins.hermind.KEY VALUE` (do not
hand-edit `config.yaml`).

| Key | Default | Meaning |
|---|---|---|
| `db_path` | `$HERMES_HOME/hermind.db` | database file |
| `auto_capture` | `true` | store turns after each reply |
| `skip_sources` | `cron` | session sources that are never captured |
| `prefetch_limit` / `prefetch_chars` | `4` / `1200` | maximum notes / character budget per turn; a limit of `0` disables per-turn recall |
| `prefetch_line_chars` | `60` (Hermes) | A short preview may show the question but cut off the answer. Use `memory_get` with the returned ID for the full note, or try `hermes config set plugins.hermind.prefetch_line_chars 160` and restart the client. |
| `prefetch_vectors` / `prefetch_vector_timeout` | `true` / `3.0` | fuse embedding hits into automatic recall (lexical only on failure or timeout) |
| `prefetch_min_weight` | `1.0` | skip automatic recall for prompts with no topic word (filler only); `0` disables |
| `extract_merge_similarity` | `0.5` | an extracted fact this close to an existing note refreshes that note instead of adding a copy; `0` disables |
| `review_queue` | `true` | LLM-extracted notes start as `[pending]` until confirmed with `memory_review` |
| `core_summary_chars` | `3500` | size cap of the pinned-notes / preferences block in the system prompt; `0` turns it off |
| `project_penalty` / `project_penalty_kinds` | `0.5` / `chat,summary` | automatic recall ranks notes of these kinds written in another project (the session's working directory) by this factor, never hides them; pinned, opened or confirmed notes are exempt; `1.0` or an empty list turns it off |
| `open_rate` | `true` | count shown / opened notes and apply the ±10 % open-rate prior; `false` disables both |
| `scope` | `default` | `{profile}` / `{platform}` placeholders allowed |
| `dedup_threshold` | `0.85` | near-duplicate similarity |
| `precompress_capture`, `mirror_builtin` | `true` | pick up facts before compression; mirror built-in MEMORY.md / USER.md |
| `phrasing_languages` | *(user's languages)* | languages the model should write alias phrasings in |
| `llm.*` | off | `enabled`, `rerank`, `capture_extract`, `base_url`, `model`, `api_key_env`, `timeout`, `extra_body`, `rerank_candidates`, `cooldown`, `pii` (`redact` default / `block` / `off`), `redact_patterns` (your own regexes) |
| `vectors.*` | off | `enabled`, `profile` (`default`/`light`/`balanced`/`quality`), `python`, `model`, `tokenizer`, `idle`, `candidates`; advanced: `model_name`, `query_prefix`, `passage_prefix`, `pooling`, `sec_per_note` |

### LLM rerank and fact extraction

```bash
hermes config set plugins.hermind.llm.enabled true
hermes config set plugins.hermind.llm.rerank true
hermes config set plugins.hermind.llm.capture_extract true
hermes config set plugins.hermind.llm.base_url https://api.deepseek.com/v1
hermes config set plugins.hermind.llm.model deepseek-flash
hermes config set plugins.hermind.llm.api_key_env DEEPSEEK_API_KEY   # the variable's NAME, never the key
hermes config set plugins.hermind.llm.extra_body '{"thinking":{"type":"disabled"}}'
```

Any OpenAI-compatible `/chat/completions` endpoint works. On every rerank the search text and about 20 short candidate
snippets are sent to that provider; leave `llm.enabled` off if that is not acceptable (see
[what is sent](privacy.md#where-your-data-goes)). A circuit breaker skips the endpoint for `cooldown` seconds after three
failures.

### Several users (profiles)

Every Hermes profile has its own database: its own notes, entities, tombstones and trust scores. Nothing is shared and
there is no cross-profile query. That is the boundary; `scope` and `tags` only separate things inside one profile. Files are
mode 600, but anyone who can log in to the same OS account can read every profile's file.

## Semantic search

[Compare the extra memory needed by each profile](limitations.md#resources).

Optional. Without it, search is lexical with synonym expansion and finds notes that share words with the question; the
semantic layer adds recall when they do not (see [how well it recalls](how-it-works.md#how-well-does-it-recall)).

```bash
hermind setup-vectors balanced                                   # private venv + model in ~/.hermes/hermind-vec
hermind embed-all --db ~/.hermes/hermind.db --profile balanced   # embed existing notes
hermes config set plugins.hermind.vectors.enabled true
hermes config set plugins.hermind.vectors.profile balanced
```

For the MCP server, pass a config file: `hermind-mcp --config vectors.json` with
`{"vectors": {"enabled": true, "profile": "balanced"}}` in it.

**MCP only (no Hermes):** `setup-vectors` and `embed-all` work the same way without Hermes installed; only the config
step above differs (a config file, not `hermes config set`):

```bash
hermind setup-vectors light                            # private venv + model in ~/.hermes/hermind-vec, even without Hermes
hermind embed-all --db ~/.hermind/memory.db            # embed existing notes
hermind-mcp --config vectors.json --write              # vectors.json: {"vectors": {"enabled": true, "profile": "light"}}
```

The vectors folder defaults to `~/.hermes/hermind-vec` and is created there whether or not Hermes is installed; `--home`
(or `$HERMIND_VEC_HOME`) points `setup-vectors` and `embed-all` at another folder, and `setup-vectors --json` prints the
folder it used or would use as `"home"`.

`setup-vectors` needs the network once (PyPI for the worker's packages, Hugging Face for the model); every model is
pinned to a revision and a checksum. `--dry-run` shows what would be downloaded and where. Everything goes into one
folder (`$HERMIND_VEC_HOME` to choose another), with no cache elsewhere, so deleting it removes the semantic layer
completely. onnxruntime's official builds send usage telemetry to Microsoft by default; the worker runs with
`ORT_DISABLE_TELEMETRY=1`, so nothing is sent.

Pick one model profile. All run locally on the CPU. Each note keeps one vector, so switching replaces the old ones: run
`setup-vectors` and `embed-all` again, and going back means embedding again (back up first with
[`hermind/tools/backup.py`](import-export.md#backup)). Measure on your own notes before switching.

| Profile | Model | File | RAM while awake | Embedding 5,000 notes* |
|---|---|---|---|---|
| `default` | multilingual-e5-small (int8) | 118 MB | ~495 MB | about 12 s |
| `light` | bekko-static-embedding-v1 | 52 MB | ~180 MB | about 1 s |
| `balanced` | hs-embed-1 (Hindsight, MIT) | 152 MB | ~610 MB | about 17 s |
| `quality` | bge-m3 (int8) | 568 MB | ~960 MB | about 2 min |

\* Short notes (about 80 characters) on a 4-core server; longer notes take proportionally longer. The worker stops after 5 idle minutes and frees its memory. `default` stays the default so existing
installs keep their vectors. `quality` needs a longer wait per batch, which the profile already sets (`sec_per_note`).
If the worker runs against an encrypted database, install `sqlcipher3` in its venv too (see
[Encryption](privacy.md#encryption)). Semantic search is not supported on Windows yet ([limitations](limitations.md)).

## Optional LLM tools

Offline scripts in `hermind/tools/` of a checkout (`tools/` in the installed plugin folder). None runs by itself, nothing in the plugin
calls them and Hermind installs no cron job. They send note text to the endpoint you name and cost tokens; they take
`--base-url`, `--model` and `--api-key-env` (the variable's name, never the key). For DeepSeek, add
`--extra-body '{"thinking": {"type": "disabled"}}'` or most batches time out. Back the database up first.

| Tool | Needs an LLM | What it does |
|---|---|---|
| `hermind/tools/backfill_aliases.py --db DB` | yes | Writes alternative phrasings for old notes (one call per batch of notes; the model never sees questions). `--dry-run`, `--kinds`, `--limit`, `--since YYYY-MM-DD\|last`, `--rebuild`. Never on the search path |
| `hermind/tools/build_summaries.py --db DB` | yes | Per-entity consolidated summaries. `--stale-only` for incremental runs, `--entities`, `--dry-run`, `--price-in/--price-out` for a cost estimate |
| `hermind/tools/sleep_consolidate.py --db DB` | yes | Nightly review of the last day's notes (below) |

### Sleep-time consolidation

For the notes created in the last `--since-hours` (default 24, at most `--limit` 30) the model sees the recent notes plus a
few older, similar ones and may propose:

| Proposal | Effect when applied |
|---|---|
| **merge** | the redundant note is hidden behind the kept one (`status='merged'`), as in the built-in consolidation |
| **supersession** | the outdated note gets `valid_to` and leaves the default search; the newer one gets `valid_from`; `memory_search as_of=...` still finds it. The model is told to propose it only when old and new cannot both be true now, but it can get this wrong: read the dry-run reports before `--apply` |
| **aggregate fact** | a new note with `review='pending'` citing its source ids, e.g. `(綜合 #12 #15)`; it ranks lower until confirmed with `memory_review` |

Nothing is deleted. The code enforces these guards; the model is not trusted to follow them: every id must be a note the
model was shown; a merge may not lose a number; a figure in an aggregate must occur in a cited source; an aggregate needs
two real sources; pinned, locked and summary notes are never hidden; a pending note never hides a confirmed one; secrets
and forgotten text are refused; at most `--max-apply` (20) changes are made per run.

```bash
# 1. dry run (the default): prints the report, changes nothing
python3 hermind/tools/sleep_consolidate.py --db ~/.hermes/hermind.db --llm-config ~/.hermes/hermind-llm.json
# 2. apply what the guards accepted
python3 hermind/tools/sleep_consolidate.py --db ~/.hermes/hermind.db --llm-config ~/.hermes/hermind-llm.json --apply
# 3. undo a merge or supersession (ids are in the report); reject an unwanted aggregate with memory_review
python3 hermind/tools/sleep_consolidate.py --db ~/.hermes/hermind.db --restore 45 52
```

LLM settings use the same fields as `plugins.hermind.llm`, but the tool does not read `config.yaml`: put them in a small
JSON file (`{"base_url": "...", "model": "...", "api_key_env": "NAME_OF_ENV_VAR", "extra_body": {...}}`), or use
`--llm-base-url/--llm-model/--llm-api-key-env`, or `HERMIND_LLM_BASE_URL/HERMIND_LLM_MODEL/HERMIND_LLM_API_KEY_ENV`. With no
endpoint and model it prints a message and exits 0. The key is read from the environment variable and never printed or
stored. Exit code 0 also means the model was unreachable or nothing qualified, so a failing endpoint never makes cron noisy;
2 means the database file was not found.

Example cron entry (not installed by Hermind): back up, then review the last 24 hours, and keep a log. Run a week of dry
runs first (drop `--apply`) and read the reports.

```cron
30 3 * * *  cd ~/.hermes/plugins/hermind && python3 tools/backup.py ~/.hermes/hermind.db && \
            python3 tools/sleep_consolidate.py --db ~/.hermes/hermind.db \
            --llm-config ~/.hermes/hermind-llm.json --since-hours 24 --limit 30 --apply \
            >> ~/.hermes/logs/sleep_consolidate.log 2>&1
```
