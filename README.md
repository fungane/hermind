# Hermind

[繁體中文](README.zh-TW.md) · [Try it](#try-it-first) · [Install](#install) · [Upgrade](docs/setup.md#upgrades-and-downgrades) · [Release notes](https://github.com/fungane/hermind/releases)

**Hermind gives Hermes and MCP clients a way to find past decisions and preferences in a new conversation.** You keep the notes in a local SQLite file. Basic search works offline without an API key or a separate database server.

Last week your team chose two databases. You remember both names, but which one handles orders and which one stores reports?

<p align="center"><img src="docs/assets/demo.svg" alt="The top result for orders is note #1, PostgreSQL. Ask about reports and note #3, SQLite, comes first." width="640"></p>

[Run this example with three fictional notes](docs/setup.md#try-a-note-without-a-client). Each search shows only its first match. The numbers are note IDs, not scores. The notes include English and Chinese keywords, so you can try either language without a translation model.

## Why Hermind

- **Switch languages.** Search in English, Chinese or Cantonese using words and synonyms. If your question and note share no terms, you can add [local semantic search](docs/setup.md#semantic-search) after downloading a model.
- **Check an earlier decision.** Set `as_of` in `memory_search` to look up what was valid on a particular day.
- **Work across projects.** In Hermes, automatic recall can rank chats and summaries from other projects lower. This changes ranking, not access. [Project ranking rules](docs/how-it-works.md#what-you-get)

The basic CLI and MCP server use Python 3.10+ and its standard library. On Linux with 5,000 short synthetic notes, the MCP server used about 29 MB of RAM when idle after 20 searches and about 40 MB at peak. These figures exclude the host agent and launcher. The optional semantic worker uses another 180–960 MB while active. [Resource limits](docs/limitations.md#resources)

**Not a fit:** you need a hosted service, a web interface, permissions for multiple people in one database or a general document search engine. You can [import supported notes and chat exports](docs/import-export.md#import).

## Install

Choose the machine where your agent runs. If a desktop app connects to a remote Hermes gateway, install the plugin on the gateway machine. An agent doing this for you should follow [AGENTS.md](AGENTS.md).

- [Hermes plugin](#hermes-plugin): automatic recall and capture.
- [MCP client](#claude-code-cursor-codex-and-other-mcp-clients): search on demand in Claude Code, Codex and other clients. Read-only by default.
- [Try it first](#try-it-first): test with a temporary database, without connecting an agent.

**Missing notes from another agent?** On a fresh install, the default Hermes profile and MCP use different files. Check the active paths and scopes, especially if you set `db_path`, `$HERMIND_DB` or `--db` or kept an older database. [Default paths](docs/assets/databases.svg) · [Sharing instructions](docs/setup.md#one-memory-for-all-agents)

### Try it first

```bash
git clone --branch v1.1.4 --depth 1 https://github.com/fungane/hermind.git
cd hermind
python3 hermind_cli.py selftest --json
```

`"ok": true` means the MCP server passed its checks on a temporary database. It does not mean your agent is connected. [Try a note without an agent](docs/setup.md#try-a-note-without-a-client) or choose one route below. Run the commands from the same checkout.

### Hermes plugin

Use the Hermes Python environment. A non-empty `config.yaml` requires PyYAML. For a named profile, add `--profile NAME` to both installer commands and use `hermes -p NAME config set memory.provider hermind` for first activation.

```bash
python3 hermind_cli.py install-hermes --dry-run --json
```

**Stop if `skipped` is true, `ok` is false or the target is wrong.** Otherwise, for a first installation in the default profile:

```bash
python3 hermind_cli.py install-hermes --json
```

Check that `ok` and `verify.files_identical` are true and the install was not skipped. Only then note your previous provider and run `hermes config set memory.provider hermind`. Restart the gateway and desktop app. [Upgrading an existing install?](docs/setup.md#upgrades-and-downgrades)

### Claude Code, Cursor, Codex and other MCP clients

```bash
python3 hermind_cli.py config claude-code --source checkout --json
```

Replace `claude-code` with your client’s name. Apply the printed settings and restart the client. Generating a configuration does not install it. Access is read-only by default; add `--write` only if you want the agent to save notes. [Client setup and testing status](docs/setup.md#mcp-clients) · [Optional Claude Code recall hook](docs/setup.md#automatic-recall-in-claude-code)

### Verify the connection

In a new conversation, ask the agent to run `memory_search` for a known test note and then `memory_get` for its ID. If writes are enabled and you have no test note, first save a fictional decision in a separate conversation. A successful search proves access, not automatic recall. [Troubleshooting](docs/limitations.md#recall)

## How it works

Hermes can include pinned notes and preferences at the start of a conversation, then retrieve short excerpts for individual questions. An MCP client can call the search tools directly. [See the shared-database workflow](docs/assets/how-it-works.svg) · [How retrieval is measured](docs/how-it-works.md#how-well-does-it-recall)

## Your data

Local storage does not make a chat private. Your agent may send recalled text to its model provider. People sharing an operating-system account may be able to read the same files. [Privacy and encryption](docs/privacy.md)

- **Changing a decision?** Use `memory_update` with the full replacement text. [How search works](docs/how-it-works.md#read-path)
- **Forgetting a source?** `memory_forget` can delete entire linked summaries, even after manual edits, without asking for confirmation. After upgrading, restart Desktop and start a new conversation. Resumed conversations can keep old tool descriptions. [Save unrelated changes first](docs/privacy.md#forgetting-a-note).
- **Moving your notes?** With the installed CLI, `hermind export --out notes.json` exports notes, not the whole database. For recovery use a [verified backup](docs/import-export.md#backup).

**Illustrated guides**

[From a note to an answer](docs/assets/note-path.svg) · [Date filters](docs/assets/as-of.svg) · [Data flow](docs/assets/privacy.svg) · [Forgetting a source](docs/assets/forget.svg) · [Semantic search RAM](docs/assets/resources.svg)

## Support

Linux and macOS are tested. Windows is not officially supported. [Known limitations](docs/limitations.md) · [Changelog](CHANGELOG.md)

[Open an issue](https://github.com/fungane/hermind/issues/new/choose) with fictional examples only. [Report security concerns privately](.github/SECURITY.md). An AI assistant helps triage issues; the maintainer reviews and sends replies. [External pull requests are not accepted](.github/CONTRIBUTING.md).

The maintainer designed, reviewed and tested Hermind. Claude (Anthropic) wrote most of the code through Claude Code and Hermes. This independent project is not affiliated with or endorsed by Nous Research, Anthropic or other vendors. [MIT license](LICENSE).
