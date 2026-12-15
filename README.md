<div align="center">

# Hermind

**Long-term memory for AI agents, in one SQLite file on your machine.**

Find past decisions and preferences in a new conversation, in English, Chinese or Cantonese. Hermind works with Hermes and MCP clients. Basic search runs offline without an API key or a database server.

English · [繁體中文](README.zh-TW.md)

[![version 1.1.4](https://img.shields.io/badge/version-1.1.4-blue)](https://github.com/fungane/hermind/releases/tag/v1.1.4) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml) [![core runtime: stdlib only](https://img.shields.io/badge/core%20runtime-stdlib%20only-green)](docs/setup.md#install) [![license MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

[Quick Start](#quick-start) · [Install](#install) · [Docs](#documentation) · [Releases](https://github.com/fungane/hermind/releases)

</div>

---

## What it does

Last week, your team chose two databases for Atlas. In a new conversation, you ask about orders in Chinese, then switch to English to ask about reports.

<p align="center"><img src="docs/assets/demo.svg" alt="Which database stores orders? (訂單用哪個資料庫？) First match: #1, PostgreSQL. For reports: #3, SQLite." width="608"></p>

The illustration shows the **first match** for each search, not a generated reply. The numbers are note IDs. The notes have keywords in both languages, so no translation model is needed. [Try the same searches](#quick-start).

## Why Hermind

- **Keep decisions across conversations.** Hermes can recall notes automatically. Claude Code, Codex and other MCP clients can look them up on demand.
- **Find a note in another language.** Basic search matches words, keywords and synonyms. For questions with little vocabulary in common, you can add [local semantic search](docs/setup.md#semantic-search).
- **Ask what was true on a date.** Use `as_of` with `memory_search` to filter by validity. Ordinary searches do not enforce those dates. [See the date example](docs/assets/as-of.svg).
- **Keep projects in context.** Hermes can rank other projects’ chats and summaries lower. This changes relevance, not access rights. [Ranking rules](docs/how-it-works.md#what-you-get).

**A good fit** if you want local notes you can inspect, edit and move. Look elsewhere if you need a hosted service, a web dashboard, per-user permissions in one database or a general document search engine.

## Quick Start

Try the example with Git and Python 3.10+. You do not need Hermes, a model or an API key.

```bash
git clone --branch v1.1.4 --depth 1 https://github.com/fungane/hermind.git
cd hermind
python3 hermind_cli.py selftest --json
```

Look for `"ok": true`. This checks the MCP server on a temporary database. It does not connect your agent.

**Save three notes and search twice.** Run this in the checkout only if `./example.db` does not exist. The example creates its own local file, separate from your agent’s notes.

```bash
python3 hermind_cli.py remember --db ./example.db --kind decision \
  "Atlas uses PostgreSQL for orders" \
  --keywords "orders database 訂單 資料庫"
python3 hermind_cli.py remember --db ./example.db --kind tech \
  "Atlas caches product photos in Redis" \
  --keywords "products photos 商品 圖片"
python3 hermind_cli.py remember --db ./example.db --kind decision \
  "Atlas uses SQLite for reports" \
  --keywords "reports database 報表 資料庫"
python3 hermind_cli.py search --db ./example.db "訂單用哪個資料庫？"
python3 hermind_cli.py search --db ./example.db "Which database stores reports?"
```

The first match for each question should be:

```text
#1 [decision] Atlas uses PostgreSQL for orders
#3 [decision] Atlas uses SQLite for reports
```

Other matches may follow. [Try the questions in both languages](docs/setup.md#try-a-note-without-a-client).

## Install

Choose **one** route below. Use the checkout from [Quick Start](#quick-start) on the machine running your agent. For a remote Hermes gateway, that means the gateway host. [Already installed? Read the upgrade and rollback guide](docs/setup.md#upgrades-and-downgrades). If an agent is installing for you, give it [AGENTS.md](AGENTS.md).

### Hermes plugin

For automatic recall and capture, use the Hermes Python environment. If `config.yaml` is non-empty, you also need PyYAML. For a named profile, add `--profile NAME` to **both** installer commands and use `hermes -p NAME config set memory.provider hermind` for activation.

```bash
python3 hermind_cli.py install-hermes --dry-run --json
```

**Stop if `skipped` is true, `ok` is false or the target is wrong.** For a first installation in the default profile, continue with:

```bash
python3 hermind_cli.py install-hermes --json
```

Check that the installer did not skip and that `ok` and `verify.files_identical` are both true. Record the previous provider before running `hermes config set memory.provider hermind`. Restart the gateway and desktop app when it is safe to do so.

### Claude Code, Cursor, Codex and other MCP clients

For on-demand search, generate a configuration for your client. Replace `claude-code` with the client name, such as `codex`.

```bash
python3 hermind_cli.py config claude-code --source checkout --json
```

Apply the printed settings and restart the client. **MCP is read-only by default.** Add `--write` only if you want the client to save notes. [Client setup and test status](docs/setup.md#mcp-clients) · [Optional Claude Code recall hook](docs/setup.md#automatic-recall-in-claude-code)

### Verify the connection

Ask the agent in a new conversation to call `memory_search` for a known note in its own database, then `memory_get` for the returned ID. If writing is enabled, you can first save a fictional decision in another conversation. The Atlas notes in `example.db` will not appear by default. A successful lookup proves access, not automatic recall. [Troubleshooting](docs/limitations.md#recall)

## How light is it?

| Component | Basic setup |
| --- | --- |
| Storage | One local SQLite file per database |
| CLI and MCP runtime | Python 3.10+ and the standard library |
| Basic search | No model, API key or separate database server |
| MCP server RAM | About 29 MB idle after 20 searches; about 40 MB peak |

The RAM figures come from a Linux run with 5,000 short synthetic notes. They exclude the host agent and launcher. The optional semantic worker uses **another 180–960 MB** while running, depending on the model. [Compare models](docs/assets/resources.svg) · [Resource limits](docs/limitations.md#resources)

## How it works

Hermes can include pinned notes and preferences when a conversation starts. For each question it can then retrieve a few relevant excerpts. An MCP client can call the search tools directly.

<p align="center"><img src="docs/assets/note-path.svg" width="580" alt="Save a note, rank matches, return excerpts, then read the full note. A match alone does not prove the model used it."></p>

An optional review can merge near-duplicates and flag outdated notes. Feedback adjusts how much the system trusts a note.

A high rank does not guarantee that a note fits the character budget. The recall log records what the plugin returned, not what the model used. [Retrieval and capture](docs/how-it-works.md#read-path) · [Shared database workflow](docs/assets/how-it-works.svg)

## Your data

**Where are my notes?** A fresh default Hermes profile uses `~/.hermes/hermind.db`. Standalone MCP uses `$HERMIND_DB` or `~/.hermind/memory.db`. An existing `decision_memory.db`, a named profile or a path override can change this. To share notes, check the actual file **and** the visible scope. [Default paths](docs/assets/databases.svg) · [Sharing instructions](docs/setup.md#one-memory-for-all-agents)

- **Edit:** open the note first. Give `memory_update` the full replacement text. Earlier versions remain in the note history.
- **Forget:** `memory_forget` can delete **entire linked summaries without confirmation**, even if you edited them. [Save and verify unrelated content separately first](docs/privacy.md#forgetting-a-note). After an upgrade, restart Desktop and open a new conversation; resumed chats may retain old tool descriptions.
- **Move:** [import supported notes or chat exports](docs/import-export.md#import). The installed CLI’s `hermind export --out notes.json` exports notes, not the whole database. For recovery, make a [verified backup](docs/import-export.md#backup).

## Privacy

**Local storage does not make a chat private.** Your agent may send recalled text to its model provider. Optional Hermind model features may also send text to the endpoint you configure. People sharing an operating-system account may be able to read the same files.

Search logs can include note IDs, ranks and up to 200 characters of a cleaned query. [Data flow](docs/assets/privacy.svg) · [Encryption](docs/privacy.md#encryption) · [What forgetting removes](docs/assets/forget.svg)

## Documentation

| Guide | What you’ll find |
| --- | --- |
| [Setup](docs/setup.md) | Configure a client, share a database or upgrade |
| [How it works](docs/how-it-works.md) | Understand ranking, feedback, history and consolidation |
| [Your privacy](docs/privacy.md) | Check what stays local and what can leave the host |
| [Import & export](docs/import-export.md) | Move notes, back up a database or restore it |
| [Limitations](docs/limitations.md) | Diagnose missing results and check platform support |
| [Agent guide](AGENTS.md) | Let an AI agent install and verify Hermind |
| [Changelog](CHANGELOG.md) | Check what changed between versions |

## Support

Linux and macOS are tested. Windows is not officially supported.

[Open an issue](https://github.com/fungane/hermind/issues/new/choose) with fictional examples only. [Report security concerns privately](.github/SECURITY.md). An AI assistant helps triage issues; the maintainer reviews and sends replies. [External pull requests are not accepted](.github/CONTRIBUTING.md).

## How Hermind was built

The maintainer designed, reviewed and tested Hermind. Claude (Anthropic) wrote most of the code through Claude Code and Hermes Agent. This independent project is not affiliated with or endorsed by Nous Research, Anthropic or other vendors.

## License

Hermind is released under the [MIT License](LICENSE).
