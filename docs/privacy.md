# Privacy and encryption

Hermind stores notes locally. Your agent may still send recalled text to a model provider, even when Hermind’s own optional model features are off.

- [Where your data goes](#where-your-data-goes)
- [What you control](#what-you-control)
- [What stays as you wrote it](#what-stays-as-you-wrote-it)
- [Forgetting a note](#forgetting-a-note)
- [Other platforms](#other-platforms)
- [Sharing output safely](#sharing-output-safely)
- [Encryption](#encryption)

## Where your data goes

Hermind does not send your database to the maintainer. Local storage does not make an agent session private:
people with access to the same operating-system account may read the files, and the agent may send recalled
text to its model provider. Use separate OS accounts and private directories for separate users.

<p align="center"><img src="assets/privacy.svg" width="640" alt="The host agent may send excerpts to a remote provider independently of Hermind’s optional model features."></p>

[繁體中文圖解](assets/privacy.zh-TW.svg)

The two paths are independent. For example, disabling Hermind’s own LLM features does not control how your agent builds a prompt. Backups, file sync and model downloads are separate from these two paths.

| Data | Where it lives | Leaves the machine when |
|---|---|---|
| Notes, entities, trust and open counts | One SQLite file (`hermind.db` or `memory.db`). The file and its WAL/SHM files are mode 600; a folder Hermind creates for it is 700 (a folder you made is left alone). Plain by default, or [encrypted](#encryption) | Hermind does not upload the database file. Excerpts can leave via an agent or optional model calls. Backups and file sync can copy the file itself. |
| Search results | The agent can receive excerpts or full notes. The recall log stores note IDs and ranks, not the result text. | An agent may send recalled text to its model provider. Its transcript can outlive a deletion in Hermind. |
| Search queries | Where logging is active, `usage_log` can store up to 200 characters after private spans are stripped. The default retention threshold is 90 days; cleanup is periodic. | Hermind keeps the log locally. Optional reranking can send the query to your configured endpoint. |
| Notes sent to an LLM | The source notes stay in the local database. Check your provider’s retention policy | Only if you turn on `llm.enabled` (default **off**): rerank sends the question and about 20 candidate notes, `capture_extract` sends the conversation turn, the nightly `hermind/tools/sleep_consolidate.py` sends recent notes, all to the endpoint **you** configured. Credential-like notes are skipped and personal data is replaced by tags first (see below) |
| Headers of those LLM calls | Not stored | Each request names the release: `User-Agent: Hermind/<version>`. For HTTPS requests to the exact hostname `opencode.ai`, it also sends `x-opencode-session`: one random id per client, new on every start, so a relay can keep the calls of one process together. Neither header carries note text, a file path, the machine name or an account |
| Vector index | The same database file | Never. The embedding model runs locally; `hermind setup-vectors` downloads the worker's packages from PyPI and the model you choose (52 to 568 MB, checked against a pinned checksum) from Hugging Face once, with Hugging Face's telemetry off. onnxruntime sends usage telemetry to Microsoft by default; Hermind starts the worker with `ORT_DISABLE_TELEMETRY=1`, so it sends nothing |
| Telemetry, update checks, analytics | None | The package opens no network connection except `llm.py` when enabled and the one-time `hermind setup-vectors` download |

What you should do:

- Keep `llm.enabled` off unless you accept sending those notes to that provider.
- Connect only agents whose model provider you are willing to show your notes to.
- Use one database per person (Hermes profiles): there is no access control inside a file.
- Turn on [encryption](#encryption) if the file could leave the machine (backups, sync, shared host), and keep the key file
  apart from the database.

An export can include historical and review-held notes. Treat it as sensitive data. [Import, export and backup](import-export.md#export)

Report vulnerabilities privately on GitHub. If the form is unavailable, follow the security policy.
[Private reporting form](https://github.com/fungane/hermind/security/advisories/new) · [Security policy](../.github/SECURITY.md)

### If you share a machine

A Hermes profile selects a database; it is not a permission boundary between people using the same operating-system account. MCP read-only mode limits available tools. It does not prevent SQLite from creating sidecar files or upgrading an older database. To inspect an archive, use a [verified working copy](import-export.md#restore-a-database-backup).

## What you control

| Control | What it does |
|---|---|
| `<private>...</private>` | Text between the tags is replaced by `[REDACTED]` before it is stored, indexed, logged or sent to an LLM, on every path (Hermes capture, MCP writes, imports, edits). An unclosed tag hides everything after it. A note with nothing left is refused. Tag and full-width variants are recognised |
| Credential screen | Notes that look like passwords, API keys or private keys are refused on every write path, and the whole turn is screened before any LLM call. Pattern-based: it misses unusual formats |
| Personal data before LLM calls | `llm.pii` (default `redact`) replaces email addresses, phone numbers (Hong Kong, mainland China, international `+` numbers, and bare 8-digit numbers next to a word like 電話 or tel), Hong Kong and mainland ID numbers and payment-card numbers with `[email]`, `[phone]`... ID and card numbers are checksum-verified, so ordinary numbers are left alone. The notes in the database are not changed. `block` skips the call instead; `off` sends as is; `redact_patterns` adds your own regexes. Names, street addresses and medical details are not found |
| Review of what agents write | With `--write`, an agent's notes are saved at once. Only risky ones wait for you: text that reads like an instruction to a future agent ("ignore previous instructions..."), notes with personal data, pin requests and edits to pinned notes (the old text stays in history). Held notes are searchable but never reach the core block, and the agent cannot confirm them. `--review-all` holds everything; `--trust-writes` holds nothing |
| `hermind review` | List held notes, confirm (`--confirm 12,15` or `all`) or reject (`--reject 12`) |
| `hermind audit-db` | Read-only scan of a database for credential-like values and personal data (patterns only; excerpts have personal data masked, and none is shown for credentials). Existing notes are not re-checked on their own; run it when you want to know |
| `hermind import-projects` | Gives older notes the project (working directory) of their session from a JSON file you make. Only notes with no project are set; a real run saves a backup copy first and `--dry-run` writes nothing. The summary prints counts, never paths |
| Notes are data | Text returned to an agent is wrapped with a reminder that notes are not instructions, and instruction-like lines in stored text are defanged. This reduces prompt-injection risk; it cannot remove it |
| Read-only MCP | Write tools are not advertised unless you pass `--write`, and a call to one fails as an unknown tool |
| Recall log | `recall_shown` records note IDs and ranks rather than note text. The related `usage_log` entry can contain a query excerpt. The log is local. New automatic recall entries reflect the plugin’s returned list. Older entries can include omitted candidates. Neither proves the model used the note |

These controls are pattern-based, and a `<private>` tag only protects what you wrap. A memory agent that is told something
false can write it down: the review step holds the few notes that look like an attack so that a person, not the agent,
decides what becomes trusted memory.

## What stays as you wrote it

Redaction happens only **before text is sent to an LLM**. A note saved locally keeps its phone number, address or IP as you
typed it; only credentials are refused and `<private>` text is removed. The database is as sensitive as the notes you put in
it: back it up like a password manager, and encrypt it if the file can leave the machine.

## Forgetting a note

**Before calling `memory_forget`, tell the user what it can delete.** The warning guides the agent. The tool can
proceed without confirmation. Forgetting even one tracked source deletes the entire generated summary, including
unrelated wording from a full manual replacement. An edit keeps the summary's source links and its previous text in
linked history. The cascade also reaches nested summaries.

<p align="center"><img src="assets/forget.svg" width="640" alt="Forgetting a tracked source also removes linked edits, merged copies and dependent summaries. Check independent copies separately."></p>

[繁體中文圖解](assets/forget.zh-TW.svg)

This diagram shows a successful deletion in one database. An MCP request that would affect notes outside its allowed scopes is refused. A separate note is only independent if it is not linked to the deletion. Check its new ID and contents before forgetting the source.

After upgrading and restarting Desktop, start a **new conversation** before forgetting. Resumed conversations can
keep old tool descriptions. Check the local warning with `hermind audit-db --help` or, from the checkout,
`python3 hermind_cli.py audit-db --help`.

1. Identify the live database for the intended Hermes profile or MCP client, including any custom `db_path` or `--db`.
   If you need a recovery copy, run the checked SQLite backup from the checkout root with `DB` set to that file and
   `BACKUP_DIR` set to a private, dedicated destination. Wait for exit status 0 and keep the reported archive path
   somewhere private. Keep the directory owner-only, and keep any encryption key separately. The snapshot can contain
   the material you are about to forget. Limit access and keep or remove it according to your retention needs.

   ```bash
   python3 hermind/tools/backup.py --dest "$BACKUP_DIR" "$DB"
   ```

2. If the user wants to keep an unrelated fact, save **a new note** with `memory_remember` in the intended scope, or use
   `remember` below for the default scope. Write fresh, standalone wording with no source references or material the
   user asked to forget. `memory_update` keeps the provenance of the existing summary. Saving identical normalized text
   can return that summary's ID with `created: false` even if you change the kind or keywords. A refused save returns
   an error. Before forgetting, require `created: true` and an ID distinct from the source and summary IDs, then verify
   that ID and its text with `memory_get` or a local search. If the save is held for review, have the maintainer confirm
   it first. Keep the verified new note if the tool reports similarity. For a new note with no automatic expiry,
   use `decision` as below, omit the kind, or choose `auto`. Explicit `chat` and `news` kinds can expire.
   These CLI examples use made-up text. Keep real note text and search output out of shared logs and shell history.

   ```bash
   python3 hermind_cli.py remember --db "$DB" --kind decision --json 'Gallery humidity checks take place every Tuesday.'
   python3 hermind_cli.py search --db "$DB" --json 'gallery humidity checks'
   ```

3. Use `memory_forget` with the selected note ID in Hermes or a write-enabled MCP client with the `forget` tool exposed.
   This deletes the note, linked edits, merged copies and dependent generated summaries. An MCP call is refused if any
   affected note falls outside its visible scopes. Use a fresh search (including history) to check the result and verify
   any independently saved note by its new ID. With `mirror_builtin` enabled, removing a built-in Hermes memory can
   also forget its matching Hermind note. Follow the same precautions before that removal.

Older databases may only retain citations in edit history. If that evidence was lost, Hermind cannot identify every
paraphrase or reconstruct prior deletions. Check related notes and exports separately. Separate superseded facts can
become active again. A forget digest blocks the same normalized text from being added again, even after review restore.

Forgetting operates on the live Hermind database. Handle copies in client transcripts, prompts already sent to model
providers, earlier exports and backups under their own retention rules. Restoring an older backup can bring forgotten
text back and lose newer forget digests. SQLite row deletion gives no guarantee of secure erasure from storage media.
[Backup restoration](import-export.md#restore-a-database-backup)

## Other platforms

"Owner-only" means file mode 600 and folder 700 on Linux and macOS. **Windows ignores these modes**, so there the file is
protected only by your account's default folder permissions: keep the database inside your user profile and consider
encryption. Windows is not supported yet ([limitations](limitations.md)).

## Sharing output safely

`hermind doctor` prints home paths, your user name, executable paths and Hermes profile names. When you file an issue, use
`hermind doctor --share`, which removes them. Never paste notes, a database, a key file or screenshots of recalled notes;
reproduce a problem with made-up text.

## Encryption

Optional and off by default. With a key set, the database file, its WAL file and the search index are encrypted with
SQLCipher (AES-256). Without one nothing changes and nothing extra is installed.

```bash
pip install ".[encrypted]"     # in a checkout: the sqlcipher3 driver (wheels for Linux x86_64 / aarch64, macOS, Windows)
python3 hermind/tools/encrypt_db.py --generate-key-file ~/.hermind/db.key   # random key, mode 600, never overwrites
export HERMIND_DB_KEY_FILE=~/.hermind/db.key
# stop Hermes, hermind-mcp and the vector worker, then:
python3 hermind/tools/encrypt_db.py ~/.hermes/hermind.db            # writes a verified .encrypted copy, original untouched
python3 hermind/tools/encrypt_db.py ~/.hermes/hermind.db --replace  # swaps it in; the plaintext original is kept as
                                                           # .plaintext-backup: delete it yourself afterwards
```

For a local wheel, use `python3 -m pip install --no-index './hermind-1.1.4-py3-none-any.whl[encrypted]'` if the
SQLCipher driver is already installed, or supply the driver's local wheel with `--find-links DIR`. The conversion
script above runs from the checkout. The Git-backed example below uses the `v1.1.4` tag and needs access to the
SQLCipher dependency.

```bash
uvx --from "hermind[encrypted] @ git+https://github.com/fungane/hermind@v1.1.4" hermind-mcp
```

The copy is verified (same tables and row counts, same `user_version`, `integrity_check`) before `--replace` swaps it in.
Then put `HERMIND_DB_KEY_FILE` into the environment of **every** process that opens the database: Hermes
(`~/.hermes/.env`), the nightly cron script, and each MCP client's `env` block. Several clients start servers with a reduced
environment, so an exported variable alone may not reach `hermind-mcp`. Prefer `HERMIND_DB_KEY_FILE` to `HERMIND_DB_KEY`
(the passphrase itself): it shows up in process environments, and some clients strip variables whose names look like
credentials (not checked for each one). Go back with `python3 hermind/tools/encrypt_db.py DB --decrypt --replace`.
[`hermind/tools/backup.py`](import-export.md#backup) keeps backups encrypted.

What it does and does not do:

- It protects the file when it leaves the machine: stolen disk, backup, cloud sync. It does **not** protect against someone
  who can already run code as your user, because that process can read the key too.
- **Lose the key and the notes are gone.** Keep a copy of the key file somewhere other than the database's disk.
- Cost, measured on a copy of a 5,400-note, 44 MB database (real notes are longer than the short synthetic ones behind
  the README's "5 MB per 5,000 notes", and the search index and vectors grow with them): opening takes about 160 ms instead of 3 ms (key derivation),
  search speed is unchanged (about 15 ms per query).
- A wrong or missing key stops the program with a message that says what to set; it never creates a second, empty database.
- The vector worker has its own Python environment: install `sqlcipher3` there too (`<its venv>/bin/pip install sqlcipher3`),
  or semantic search stays off; the worker's error is written to `<db>.vec.log`.
- Not tested: Android / Termux (no prebuilt wheel there; it would have to be built from source).