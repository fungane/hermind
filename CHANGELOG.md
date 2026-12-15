# Changelog

For a short summary of each release in English and Traditional Chinese, see [GitHub Releases](https://github.com/fungane/hermind/releases). Before changing versions, read [Upgrades and downgrades](docs/setup.md#upgrades-and-downgrades). Historical entries describe their own versions.

## 1.1.4

- Hermes now logs only the notes included in each automatic recall block. For example, if a search finds four notes but only two fit, the event records two. Opening a note or giving feedback no longer links it to an event that omitted it. An earlier matching event in the same conversation can still be used.
- Concurrent automatic recall and note reads or feedback now use the same lock when accessing the recent listing history.
- The two READMEs now link to a reproducible bilingual search example and illustrated guides. The installer guide separates a passed self-test from a connected agent and explains when to stop after a skipped installation.
- The fix applies to new events only. It does not change search order, the text returned, character limits or database format 6. A log entry does not prove the model saw or used a note. If you only use MCP, you can skip this patch for the logging change. [Upgrade and rollback](docs/setup.md#upgrades-and-downgrades).

### 繁體中文

- Hermes 現在只記錄自動回想實際交出的筆記。例如搜尋找到四則，但只有兩則放得下，這次便只記兩則。其後讀取筆記或提供回饋時，不會再連到沒有列出該筆記的事件；同一段對話中較早曾列出它的事件仍可作為依據。
- 自動回想和筆記讀取或回饋同時進行時，會協調對近期紀錄的存取，避免讀取途中紀錄被更改。
- 中英文首頁新增可重做的雙語搜尋例子和圖解。安裝指南分開說明自我測試和實際連接，亦指出安裝被跳過時應在哪一步停下。
- 修正只適用於新紀錄，不改變排序、回傳文字、字數上限或資料庫格式 6。紀錄不能證明模型看過或採用了筆記。只用 MCP 的用戶毋須為這項修正升級。[升級及回退指引](docs/setup.md#upgrades-and-downgrades)。

## 1.1.3

- Hermes and MCP add guidance to the `memory_forget` tool description. `audit-db` shows the same warning in its output
  and help. `memory_forget` can proceed without confirmation. Forgetting even one tracked source deletes the entire
  generated summary, including unrelated text added in a full replacement. Edits retain source links, and forgetting
  follows them into nested summaries. To keep unrelated edits, save fresh standalone wording in a separate note and
  verify the new ID and text before forgetting. [Before forgetting](docs/privacy.md#forgetting-a-note)
- Follow linked history when restoring a merge branch and resolving old IDs. Older releases can interpret stale IDs
  differently and may miss tracked derivatives that 1.1.3 removes.
- Check the local profile database when generating client and hook settings. Select automatic rollback by backup
  timestamp. Respect automatic recall limits, including values below three and above five. The Windows deployment
  refusal test uses Git Bash.

**Upgrade or downgrade.** Database format stays at 6. The base CLI and MCP run offline with Python 3.10+ and its standard
library. Use the `v1.1.3` checkout for Hermes or MCP, or an existing 1.1.3 wheel for MCP. Back up the target database
first. Preview Hermes upgrades with `install-hermes --dry-run --json`, then apply using the same profile. For MCP,
save the client and hook entries before repointing them. Check for the warning locally with `hermind audit-db --help`
or `python3 hermind_cli.py audit-db --help` from the checkout. After upgrading and restarting Desktop, start a
**new conversation** before forgetting. Resumed conversations can keep old tool descriptions.

To downgrade, verify the older code against a private copy of the current database. Preview the printed Hermes
plugin rollback command with `--dry-run --json` before applying, or restore the prior MCP and hook entries and restart
the client. Keep the live database in place. If the older code cannot use the current format or its forget behavior is
insufficient, keep 1.1.3. Restoring an old snapshot can reintroduce forgotten text and discard later changes.
[Commands](docs/setup.md#upgrades-and-downgrades)

### 繁體中文

- Hermes 和 MCP 在 `memory_forget` 的工具說明加入提示，`audit-db` 的輸出及說明亦會顯示同一提示。
  提示供代理參考，`memory_forget` 可直接執行，毋須確認。忘記任一可追蹤來源會刪除整則產生的摘要，即使曾完整換成無關文字亦然。
  編輯會保留來源連結，忘記亦會沿連結處理巢狀摘要。如要保留無關的編輯內容，先用全新的獨立文字另存為一則筆記，再核對新編號及內容。
  [忘記前的步驟](docs/privacy.md#forgetting-a-note)（英文）
- 復原合併分支及查找舊編號時會沿歷史連結處理。舊版可能以不同方式解讀舊編號，亦可能漏刪 1.1.3 能追蹤的衍生摘要。
- 產生客戶端及掛鈎設定時會檢查本機設定檔的資料庫。自動還原按備份時間選取。自動回想會遵守上限，包括低於三或高於五的設定。
  Windows 拒絕部署的測試使用 Git Bash。

**升級或降級。** 資料庫格式維持第 6 版。CLI 和 MCP 只需 Python 3.10 或以上及其標準函式庫即可離線執行。
Hermes 和 MCP 可用 `v1.1.3` 標籤的原始碼，MCP 亦可用現有的 1.1.3 wheel。先備份所選資料庫。
以 `install-hermes --dry-run --json` 預覽 Hermes 升級，再對同一設定檔套用。MCP 應先儲存原有的客戶端及掛鈎設定，再改用新版。
在本機用 `hermind audit-db --help` 核對提示，或在原始碼目錄執行 `python3 hermind_cli.py audit-db --help`。
升級並重啟 Desktop 後，請先開啟**全新對話**再忘記筆記。繼續舊對話可能會沿用舊版工具說明。

降級前先在現用資料庫的私密副本驗證舊版。Hermes 的外掛還原指令應先加 `--dry-run --json` 預覽再套用，
MCP 則恢復舊版的客戶端及掛鈎設定後重新啟動。保留現用資料庫，切勿用舊備份覆蓋。
若舊版不支援現用格式或未能滿足忘記需求，請繼續使用 1.1.3。還原舊快照可能帶回已忘記的文字，亦會遺失較新的變更。
[指令](docs/setup.md#upgrades-and-downgrades)（英文）

## 1.1.2

The base CLI and MCP runtime runs offline with the Python standard library. The database schema stays at 6. Use the
`v1.1.2` checkout or an existing local wheel. Hermes plugin installation needs a checkout. Install, dry run, and
rollback require local PyYAML to verify a nonblank profile `config.yaml`. Use the Hermes Python environment. [Setup](docs/setup.md#install)

- Note edits save the full replacement text and commit the history, search index and review state together. An edit
  through a visible merged ID returns the current note's ID. Case-only changes are saved and identical retries preserve
  history and vectors. Historical reads follow version validity, including repeated edits and explicit date limits.
- Explicit forget removes linked versions and merged copies, tracked generated summaries that cite them, and the
  deleted notes' contribution to entity links. It preserves separate superseded facts and their own validity rules. MCP
  and Hermes check the visible scope for edits, forget, get and feedback, including the history returned by get. Review restore cannot undo explicit forget. Late vectors, generated summaries and recall
  or compression hints are checked against deleted sources. Old backups, exports and client transcripts can still contain the text.
- Exports publish complete files one at a time. A Markdown folder can contain earlier completed files if a later write
  fails. Database archives rotate per source path and retain older copies when a new snapshot fails verification.
- Checked plugin install and rollback test the candidate code on a database snapshot before replacing live code.
  Unsupported formats are refused. Plugin rollback retains the live database. Backup restoration is a separate operation.
- Check that test notes are searchable and can be forgotten on the disposable database copy. A schema number alone
  does not prove compatibility. Rotation keeps the new backup even if the clock moves back.
- Automatic capture rechecks its target before updating it and respects a concurrent forget. Forget follows restored
  edits that still belong to the note. After optional reranking, search rechecks visibility even on fallback.

### 繁體中文

CLI 和 MCP 的基本執行環境只需 Python 標準函式庫，可離線運作，資料庫結構版本維持 6。請使用 `v1.1.2` 標籤的原始碼或現有的本機 wheel 套件。
安裝 Hermes 外掛須使用原始碼目錄。若所選設定檔的 `config.yaml` 不是空白，安裝、預覽及還原都須使用備有 PyYAML 的本機 Hermes Python 環境，以驗證該檔案。[安裝說明](docs/setup.md#install)（英文）

- 編輯時須提交完整替換文字。編輯紀錄、搜尋索引及審核狀態會一併提交。經可見的已合併筆記編號編輯時，結果會傳回現行筆記編號。
  只改英文字母大小寫也會儲存，原樣重試會保留歷史及向量。查閱歷史時會按版本的有效期選取，涵蓋連續編輯及明確設定的日期界限。
- 明確要求忘記會移除相連的版本、合併副本、可追蹤引用來源的產生摘要，以及被刪筆記對實體關聯的貢獻。獨立的舊事實及其有效期規則會保留。
  MCP 和 Hermes 在編輯、忘記、按編號讀取及評價時都會核對可見範圍，讀取歷史亦然。審核還原不能撤銷明確的忘記操作。
  延後完成的向量和摘要，以及召回和壓縮提示，會檢查來源是否已刪除。
  舊備份、匯出檔及客戶端的對話紀錄仍可能載有相關文字。
- 匯出時逐一發佈已寫完的檔案。如其後某個 Markdown 檔案寫入失敗，資料夾仍可能保留較早完成的檔案。
  備份按來源資料庫各自保留。若新快照驗證失敗，舊備份會保留。
- 安裝或還原外掛前，會先用候選程式檢查資料庫快照。不支援的格式會被拒絕。還原外掛會保留現用資料庫，資料還原須另行處理。
- 安裝檢查會在可棄置的資料庫副本驗證新增後能否搜尋及忘記，不單憑結構版本判斷。即使系統時間倒退，清理舊備份時亦會保留本次新快照。
- 自動擷取在寫入時重新核對更新目標及忘記標記。忘記筆記亦會處理復原後仍與原筆記相連的編輯版本。選用重新排序時，即使排序失敗，搜尋亦會再次核對可見範圍。

## 1.1.1

- Hermind JSON import removes marked private text from scopes and link relations before using them. A private-only scope does not fall back to the default scope. Public scopes and relations still work. Import also cleans entity names, tag strings, generated keywords, learned terms and model labels. Preview and apply explain invalid `kind`, `created_at`, `trust` and `status` without quoting the input. Existing records are not rewritten.
- Clean marked private text on write and before compaction. The alias and summary batch tools mask personal data sent to the model and clean their preview and execution output.
- Optional model requests use the installed version in `User-Agent`. The session header is sent only over HTTPS to the exact hostname `opencode.ai`. Authenticated model requests do not forward keys on redirects.

## 1.1.0

Hermes plugin: automatic recall now knows which project a note came from. A user with no project (or who never
changes a setting) sees the same ranking as before for notes without a project.

- **Notes remember their project.** Each new note stores the working directory of the session that wrote it. Your home
  directory, a filesystem root and a folder above two or more projects count as no project. The value stays inside the
  database: it is never in a tool result, the MCP server's output or an export.
- **Automatic recall ranks notes from another project lower, never hides them.** `chat` and `summary` notes written in a
  different project get a factor of 0.5 (with semantic search on, a note that the embedding results also surface can be
  scaled a second time, 0.25 overall). Pinned notes, notes you opened or confirmed, and technical facts, decisions and
  preferences are not demoted; explicit searches are unchanged. Settings `project_penalty` (default `0.5`) and
  `project_penalty_kinds` (default `chat,summary`); to turn it off set `project_penalty: 1.0`.
- **Schema 6.** One new nullable column, `notes.project`. A schema 5 database is copied first
  (`<database>.bak-v5-...`, the three newest are kept) and the upgrade stops if the copy fails.
- **`hermind import-projects FILE.json`** gives notes written before the upgrade the project of their session, from a JSON
  object of session ids and working directories that you produce. It sets only notes without a project, saves a
  backup copy first, and `--dry-run` writes nothing (not even an upgrade of an older file). See
  docs/import-export.md.

- **LLM helper behind a relay.** The optional extraction/rerank client sends a `User-Agent` and, for
  `opencode.ai`, one stable session id per client, so a relay in front of an OpenAI-compatible endpoint accepts the
  call. Direct DeepSeek users see no change.

## 1.0.2

Fixes from a newcomer's install test: MCP-only installs (no Hermes) now work the way the docs say. Nothing changes
for an existing Hermes user who passes nothing new.

- `review` and `audit-db` now find the MCP database when there is no Hermes database (`$HERMIND_DB`, then
  `~/.hermind/memory.db`); with Hermes installed they use its database as before (pass `--db` for the MCP one). The
  error, when none exists, names every path it tried.
- `install-hermes --dry-run` says SKIPPED, not FAILED, when Hermes is not installed at the default place; a
  `--profile` or `--hermes-home` that does not exist is still an error.
- The semantic-search worker no longer stays a defunct process between its own idle exit and the next search.
- An install smoke test runs on every push: it builds and installs the package the way a newcomer does and walks the
  README's MCP-only route against the installed command, not the checkout.
- Corrected the "How light is it?" numbers in the README and the semantic-search profile table in docs/setup.md from
  a fresh measurement.
- Docs: an "MCP only (no Hermes)" semantic-search example, a "Running the tests" section in CONTRIBUTING.md, and the
  `claude mcp add` line now matches what `hermind config claude-code --write` prints.

## 1.0.1

Windows only; nothing changes on Linux and macOS. Windows is still not supported, but the test suite now passes there
(GitHub Actions, Python 3.10 and 3.14).

- `install-hook` writes the hook command, and `config claude-code` prints the `claude mcp add` line, with double quotes
  on Windows. Windows shells do not read POSIX single quotes, so the Claude Code hook never ran there.
- Tests that compared paths with POSIX strings now compare native paths. What cannot apply on Windows (owner-only file
  modes, semantic search) is skipped there, each with its reason.
- Three known Windows defects are listed in docs/limitations.md: `authorize-key` writes a POSIX command line,
  `encrypt_db.py --generate-key-file` gives the wrong message when it cannot make the key's folder, and output cut off
  by a closed pipe prints an `OSError` line at exit.

## 1.0.0

First public release. Long-term memory for AI agents in one SQLite file, standard library only, for the Hermes agent
and for any agent that speaks MCP. Works with no LLM and no network.

**Memory and search**
- Notes with a kind (decision, preference, tech, state, news, chat, summary), keywords, entities, pins and trust.
  Decisions, preferences and technical notes never expire, and neither does a note you save yourself without choosing
  chat or news (notes saved before this version keep the expiry they were given); automatically captured chat and news expire (90 and 14 days); idle chat, news and state notes lose rank slowly.
- Search for English, Chinese and Cantonese: BM25 with synonym groups and Traditional/Simplified folding, an entity
  graph, time words and recency, fused by reciprocal rank. About 20 ms on 5,000 notes.
- Consolidation that never deletes: near-duplicates are merged and outdated facts superseded, and every change can be
  restored. Validity dates (`valid_from`, `valid_to`) and `as_of` questions ("what did we use in September?").
  The automatic run at session start stops after 10 seconds and continues next time.
- A pinned core block, a review queue, feedback that adjusts trust, and tombstones that stop a forgotten note from being
  captured again.

**Agents**
- Hermes plugin: recall before every turn, capture after every reply, ten memory tools.
- `hermind-mcp`: an MCP server over stdio, read-only by default, `--write` for saving. Speaks the 2026-07-28 stateless
  protocol and the older `initialize` handshake. Entries for 20+ clients (`hermind config CLIENT`), notes on another
  machine over ssh with a locked key (`hermind authorize-key`), and automatic recall in Claude Code through a hook
  (`hermind install-hook`).
- `hermind` CLI for people and agents, every command with `--json`: `doctor`, `selftest`, `questions`,
  `install-hermes` (backup, verification, rollback), `config`, `remember`, `search`, `review`, `audit-db`, `export`,
  `import`, `setup-vectors`, `embed-all`, `rename-db`, `install-skill`. `AGENTS.md` is the runbook for an agent that
  installs Hermind.

**Your data**
- `hermind export`: every note in every status with all fields, entities and links, as JSON, entity/relation lines
  (`--format jsonl`) or a Markdown folder (`--format markdown`).
- `hermind import`: Markdown folders, Claude Code memory and instruction files, ChatGPT and Claude data exports,
  `AGENTS.md`-style instruction files, a pasted list, Hermes' built-in memory files and Hermind's own export. A preview
  first; `--apply` backs up, `--revert` takes a batch back. The ChatGPT and Claude export formats are not published: the
  readers follow third-party descriptions and were tested on synthetic exports only.
- Upgrades copy the database first (SQLite online backup, integrity-checked, owner-only, newest three kept) and refuse to
  run if the copy fails.

**Optional layers (off by default, fail soft)**
- Semantic search with a local model in a separate worker that exits when idle: four profiles from 52 to 568 MB, each
  pinned to a revision and checked against a SHA-256. `hermind setup-vectors` sets it up from an installed package; the
  worker runs with onnxruntime's telemetry switched off and keeps its caches in its own folder.
- LLM rerank, LLM fact extraction, a dated fact digest (`memory_reflect`), generated search aliases, entity summaries and
  a nightly review (`tools/sleep_consolidate.py`, dry run unless `--apply`), with any OpenAI-compatible endpoint you choose.
- SQLCipher encryption of the database (`tools/encrypt_db.py`).

**Privacy and safety**
- Credentials are refused; `<private>...</private>` text is never stored, logged or sent; e-mail addresses, phone,
  ID-card and payment-card numbers are redacted before any LLM call. Database files are owner-only.
- Notes an agent writes through MCP are saved at once, except risky ones (instruction-like text, personal data, pin
  requests, edits of pinned notes), which wait for the user's review.
- `hermind doctor --share` gives a report that is safe to paste into an issue.

Known limits are listed in [docs/limitations.md](docs/limitations.md). Windows is not supported yet.