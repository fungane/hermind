<div align="center">

# Hermind

**Long-term memory for AI agents, in one SQLite file on your machine.**

Decisions, preferences and facts survive between sessions and come back even when you ask in other words, in English,
Chinese or Cantonese. No server, no cloud account, no LLM or API key needed. Built first for
[Hermes](https://github.com/NousResearch/hermes-agent); any MCP-capable agent can use the same notes.

English · [繁體中文](README.zh-TW.md)

![version](https://img.shields.io/badge/version-1.1.3-blue) ![python](https://img.shields.io/badge/python-3.10%2B-blue)
![deps](https://img.shields.io/badge/runtime%20deps-stdlib%20only-green) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

</div>

---

## What it does

On day 1 the agent stores a decision (by itself, or because you asked). A week later, in a new session:

<p align="center"><img src="docs/assets/demo.svg" alt="A new session a week later: asked in Cantonese which database was chosen for orders, memory_search returns the PostgreSQL decision first and a weaker client-quote note second." width="760"></p>

That is real output from a fresh database with three notes and lexical search only. A question that shares no word with
the note can still miss; the optional [semantic search](docs/setup.md#semantic-search) closes most of that gap with a
local model (one download, no API key).

**1.1.3** adds a warning to the `memory_forget` tool description about deleting tracked sources of edited summaries.
It uses database format 6.
[Changelog and upgrade or downgrade steps](CHANGELOG.md#113)

**In 1.1.2,** edits keep exact casing and return the ID of the current note, including when you
edit through a visible merged ID. Historical reads use the validity dates of each version. Forgetting removes linked edit
history and supported derived summaries from the database. The patch also improves export writes, backup retention and
install checks. The base CLI and MCP runtime works offline with Python's standard library and uses schema 6. [Changelog](CHANGELOG.md#112)

**Privacy in 1.1.1:** Hermind cleans marked private text from selected fields when importing its own JSON. Preview and apply reports explain invalid metadata without quoting its value. Existing records are not rewritten. See the [changelog](CHANGELOG.md#111) for the batch-tool and model-client fixes.

## Install

Check out `v1.1.3` and run the commands below from that directory.

```bash
git clone --branch v1.1.3 --depth 1 https://github.com/fungane/hermind.git
cd hermind
```

To have an agent set it up, point it to the install runbook. [AGENTS.md](AGENTS.md)

**Hermes agent** (automatic recall and capture, review queue)

Install, dry run, and rollback require local PyYAML to verify a nonblank profile `config.yaml`. Use the Hermes Python environment.

```bash
python3 hermind_cli.py install-hermes --dry-run --json
python3 hermind_cli.py install-hermes --json
hermes config set memory.provider hermind          # first time only, then restart the gateway and desktop app
```

For a named profile, add `--profile NAME` to both installer commands and use `hermes -p NAME config set ...`. The
installer checks a copy of an existing database before replacing the plugin and prints a rollback command on an
upgrade. [Setup and rollback](docs/setup.md#hermes-plugin)

**Claude Code, Cursor, Codex and other MCP clients**

```bash
python3 hermind_cli.py config claude-code --source checkout --json
python3 hermind_cli.py selftest --json
```

Replace `claude-code` with your client name and apply the printed entry. Add `--write` to allow saves. The MCP server
answers when the agent calls it. Claude Code can also run the optional [recall hook](docs/setup.md#automatic-recall-in-claude-code)
before each prompt. Earlier checks covered Claude Code and the official MCP TypeScript SDK. The other snippets follow
client documentation. [MCP clients](docs/setup.md#mcp-clients)

Try a note in a scratch database without an agent:

```bash
python3 hermind_cli.py remember --db ./example.db "Atlas uses PostgreSQL for orders" --keywords "orders database 訂單 資料庫"
python3 hermind_cli.py search --db ./example.db "which database for orders"
```

In the examples below, run `hermind` from an installed package or use `python3 hermind_cli.py` from the checkout.
For local wheel and client setup commands, see [Setup](docs/setup.md#install).

## Your data

| Route | Database |
|---|---|
| MCP server and `hermind remember/search` | `~/.hermind/memory.db` (or `$HERMIND_DB`) |
| Hermes plugin | `hermind.db` in each Hermes profile, e.g. `~/.hermes/hermind.db` |

The two routes use different files unless you point them at the same one (`hermind config CLIENT --db-from-profile NAME`).
Each route uses one SQLite database. File permissions do not separate people sharing an OS account.
A connected agent may send recalled text to its model provider. [Privacy](docs/privacy.md)

**Check a first install.** If the installer prints `"skipped": true`, it did not install the plugin. Check the profile
before changing the provider. After restarting, save a made-up fact and ask about it in a new conversation. If the
reply is wrong, try `memory_search` and `memory_get` in the same profile before saving it again. The CLI example
above uses a separate file; edits and forgetting are agent tools, not CLI subcommands.

- **Export** notes and their history with `hermind export --out notes.json`. JSONL and Markdown are also available.
  Each file is published after it finishes writing. A Markdown folder can still contain earlier files from a failed run.
- **Import** from Markdown folders, Claude Code, ChatGPT or Claude exports, instruction files or another Hermind:
  `hermind import SOURCE` previews, `--apply` imports after a backup, `--revert` undoes it.
- **Edit** with `memory_update`. Send the full replacement text, including details you want to keep. Use the returned
  note ID for follow-up calls. `memory_get` can show edit history, and `as_of` can read the version valid on a given date.
- **Before forgetting**, tell the user that deleting one tracked source deletes the entire generated summary, even
  after a full replacement with unrelated text. The warning guides the agent, and `memory_forget` can proceed without
  confirmation. Save unrelated edits in a separate note and verify its new ID and text first. After upgrading and
  restarting Desktop, start a **new conversation** before forgetting. Resumed conversations can keep old tool
  descriptions. Check the local warning with `hermind audit-db --help` or `python3 hermind_cli.py audit-db --help`
  from the checkout. Use `memory_forget` in Hermes or with MCP `--write --tools search,get,remember,update,forget`.
  MCP refuses operations outside its visible scopes. Client transcripts, earlier exports and backups may still contain
  the text. [Backup and separate note steps](docs/privacy.md#forgetting-a-note)
- **Back up** before changing code or data. Schema upgrades keep the three newest upgrade copies. Manual archive
  retention applies per source database, even in a shared destination. [Import, export and backup](docs/import-export.md)

### Projects

With the Hermes plugin, each note remembers the project it was written in: the working directory of the session (your
home directory, a filesystem root and a folder that holds several of your projects count as no project). The
project is stored inside the database only; it is never shown in a result and never exported.

- **What changes:** in automatic recall, `chat` and `summary` notes written in a different project rank lower (a factor
  of 0.5; with semantic search on, a note that the embedding results also surface can be scaled a second time, 0.25
  overall). They are never hidden. Pinned notes, notes you have opened or confirmed, and technical facts, decisions and
  preferences are never demoted. A session or note with no project is never demoted, and explicit searches
  (`memory_search`, `hermind search`, the MCP server) are unchanged.
- **Settings** (`plugins.hermind`): `project_penalty` (`0.5`; `1.0` turns this off) and `project_penalty_kinds`
  (`chat,summary`).
- **Notes written before the upgrade** have no project. Give them one from a file that maps session ids to working
  directories, which you produce yourself (Hermind does not read Hermes' own databases):

  ```
  echo '{"20260301_093000_ab12cd": "/home/you/work/atlas"}' > projects.json
  hermind import-projects projects.json --dry-run     # counts only; writes nothing, not even a backup
  hermind import-projects projects.json               # saves a backup copy first, then sets the empty projects
  ```

  Only notes with no project are set, and nothing else in the database changes. Run it again whenever you like.

## Why Hermind

| | |
|---|---|
| **One file, nothing running** | No database server, no background service, no account. A search takes about 20 ms with 5,000 notes |
| **English, Chinese and Cantonese** | Synonym groups for all three, Traditional/Simplified folding, and optional local semantic search (four model sizes, 52 to 568 MB) for questions that share no word with the note |
| **Remembers when things were true** | A newer fact supersedes an older one without deleting it; `as_of` answers "what did we use in September?". Every merge can be undone |
| **Private by default** | Works fully offline. Credentials are refused, `<private>` text is never stored, personal data is redacted before any optional LLM call, risky agent writes wait for your review, the file can be encrypted |

**Good fit:** you run agents on your own machine, want their memory in a file you can read, back up and move, and do not
want to run a service. **Not a fit:** you need a hosted service, several users with access control in one database,
document ingestion or a web UI.

## How light is it?

Measured on Linux with 5,000 short synthetic notes; your numbers will vary with note length.

| | |
|---|---|
| MCP server after 20 searches | about 29 MB of RAM idle, about 40 MB at peak |
| Database | about 6 MB per 5,000 short notes |
| Optional semantic search (a separate worker that exits after 5 idle minutes) | about 180 to 960 MB of RAM while awake, depending on the model |

The MCP figures cover the Python server process. Setups using `uvx` add about 30 MB for the `uv` launcher.
[MCP client setup](docs/setup.md#mcp-clients)

## How it works

<p align="center"><img src="docs/assets/how-it-works.svg" alt="How Hermind works: recall before each prompt, capture after each reply, optional nightly review, and other agents through the MCP server, all on one SQLite file." width="760"></p>

In Hermes the agent gets ten tools: `memory_remember`, `memory_search`, `memory_get`, `memory_related` (with `timeline`
and `as_of`), `memory_update`, `memory_feedback`, `memory_forget`, `memory_list`, `memory_review` and `memory_reflect`.
The MCP server lists the four read-only ones by default, six with `--write`, and the rest when you name them.
[docs/how-it-works.md](docs/how-it-works.md) explains the data model, search and ranking, and how well it recalls. In
short: on the public LongMemEval-S set (470 English questions) lexical search alone puts the right session in the top 5
for 96.4%; on 54 casual Cantonese and English questions about one person's real notes, the right note was in the top 5
for 42 with lexical search and 49 with semantic search. One user's data: indications, not guarantees.

## Privacy

Notes stay in the file on your machine; nobody, including the author, receives them. Nothing leaves the machine unless
you turn it on: an LLM endpoint you configure for the optional tools (off by default), the one-time model download for
semantic search, and whatever your MCP client sends to its own model provider. Pattern-based redaction misses unusual
formats, and stored text can still carry prompt injection; both are reduced, not eliminated.
[docs/privacy.md](docs/privacy.md) has the full list and the encryption guide.

Report vulnerabilities privately on GitHub. If the form is unavailable, follow the security policy.
[Private reporting form](https://github.com/fungane/hermind/security/advisories/new) · [Security policy](.github/SECURITY.md)

## Documentation

| | |
|---|---|
| [docs/setup.md](docs/setup.md) | install routes, every MCP client, Hermes plugin settings, semantic search, optional LLM tools |
| [docs/import-export.md](docs/import-export.md) | bringing notes in, taking them out, backups |
| [docs/privacy.md](docs/privacy.md) | what is stored, what can leave the machine, encryption |
| [docs/how-it-works.md](docs/how-it-works.md) | data model, search and ranking, every tool, recall measurements |
| [docs/limitations.md](docs/limitations.md) | what does not work well yet |
| [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md) | install runbook for AI agents · changes per version |

## Status and support

**An early version, used daily by one person, so expect bugs.** The tests run on Linux and macOS before each release;
Windows is not supported yet. Report problems through the issue forms (they ask for what is needed and remind you not to
paste real notes). Issues are read first by an AI assistant that may draft a fix; the maintainer reviews and sends every
reply, so answers can take a few days. Please open an issue rather than a pull request: pull requests from outside are not
accepted ([CONTRIBUTING.md](.github/CONTRIBUTING.md)).

Hermind was designed by its maintainer and largely written by Claude (Anthropic) through Claude Code and the Hermes
agent, then reviewed and tested by the maintainer. The test data is synthetic. It is an independent project, not made by,
endorsed by or affiliated with Nous Research, Anthropic or any other product it works with.

## License

MIT, see [LICENSE](LICENSE).
