<div align="center">

# Hermind

**AI 代理的長期記憶，保存在本機的一個 SQLite 檔案中。**

在新對話中，用英文、中文或粵語找回以前的決定和偏好。Hermind 支援 Hermes 和 MCP 客戶端。基本搜尋可離線使用，毋須 API 金鑰或另設資料庫伺服器。

[English](README.md) · 繁體中文

[![version 1.1.4](https://img.shields.io/badge/version-1.1.4-blue)](https://github.com/fungane/hermind/releases/tag/v1.1.4) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml) [![core runtime: stdlib only](https://img.shields.io/badge/core%20runtime-stdlib%20only-green)](docs/setup.md#install) [![license MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

[快速開始](#快速開始) · [安裝](#安裝) · [文件](#文件導覽) · [版本更新](https://github.com/fungane/hermind/releases)

</div>

---

## 在新對話中找回決定

上星期，團隊為 Atlas 選了兩個資料庫。今天開新對話，你先用中文問訂單，再用英文問報表。

<p align="center"><img src="docs/assets/demo.zh-TW.svg" alt="中文問訂單，首項是第 1 則 PostgreSQL 筆記；英文問報表，首項是第 3 則 SQLite 筆記。" width="608"></p>

圖中顯示每次搜尋的**首項筆記**，不是模型生成的回答。數字是筆記編號。英文筆記附有中英文關鍵詞，所以用中文也能找到，並非自動翻譯。[親自試一次](#快速開始)。

## 為甚麼選擇 Hermind？

- **換了對話，仍可找回決定。** Hermes 可自動回想筆記；Claude Code、Codex 等 MCP 客戶端則可按需要搜尋。
- **換一種語言提問。** 基本搜尋會比對字詞、關鍵詞和同義詞。當問題與筆記的用字差異較大，可選用[本機語意搜尋](docs/setup.md#semantic-search)。
- **分清現在和當時。** 在 `memory_search` 指定 `as_of`，查閱某一天有效的記憶。一般搜尋不會按有效期排除筆記。[查看日期例子](docs/assets/as-of.zh-TW.svg)。
- **同時處理多個專案。** Hermes 可將其他專案的對話和摘要排得較後。這只影響排序，不會限制存取權限。[專案排序規則](docs/how-it-works.md#what-you-get)。

**適合**希望自行查閱、修改和搬移本機筆記的人。如果你需要代管服務、網頁控制台、同一個資料庫內的多用戶權限，或整批文件的全文搜尋，Hermind 並不適合。

## 快速開始

只需 Git 和 Python 3.10 或以上版本。試用時毋須安裝 Hermes、下載模型或申請 API 金鑰。

```bash
git clone --branch v1.1.4 --depth 1 https://github.com/fungane/hermind.git
cd hermind
python3 hermind_cli.py selftest --json
```

看到 `"ok": true`，代表 MCP 伺服器已在臨時資料庫通過自測，並不代表代理已經連接。

**儲存三則筆記，再搜尋兩次。** 請在剛下載的目錄內執行，並先確認 `./example.db` 不存在。示例會另建一個本機檔案，不會寫入代理正在使用的記憶庫。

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

兩次搜尋的首項結果應分別是：

```text
#1 [decision] Atlas uses PostgreSQL for orders
#3 [decision] Atlas uses SQLite for reports
```

下方可能還有其他結果。[改用另一種語言問同一個問題](docs/setup.md#try-a-note-without-a-client)。

## 安裝

以下兩種方式**選一種即可**。請在代理運行的主機使用[快速開始](#快速開始)下載的原始碼。若桌面程式連接遠端 Hermes 閘道，便要在閘道主機安裝。[已有舊版？先看升級及回退指引](docs/setup.md#upgrades-and-downgrades)。若由代理代為安裝，請讓它閱讀 [AGENTS.md](AGENTS.md)。

### Hermes 外掛

如需自動回想及記錄筆記，請使用 Hermes 的 Python 環境。若 `config.yaml` 並非空白，須備有 PyYAML。使用具名設定檔時，預覽和安裝指令**都要**加上 `--profile NAME`，啟用時則用 `hermes -p NAME config set memory.provider hermind`。

```bash
python3 hermind_cli.py install-hermes --dry-run --json
```

**如 `skipped` 為 `true`、`ok` 為 `false`，或安裝目標不符，請先停止。** 確認是首次安裝到預設設定檔後，才執行：

```bash
python3 hermind_cli.py install-hermes --json
```

確認安裝沒有跳過，而且 `ok` 和 `verify.files_identical` 都是 `true`。記下原有的記憶供應者，再執行 `hermes config set memory.provider hermind`。確認不會中斷其他人的工作後，重新啟動閘道和桌面程式。

### MCP 客戶端

若使用 Claude Code、Cursor、Codex 等客戶端按需要搜尋，請先產生設定。以下以 Claude Code 為例，可將 `claude-code` 換成其他客戶端名稱，例如 `codex`。

```bash
python3 hermind_cli.py config claude-code --source checkout --json
```

按照輸出套用設定，然後重新啟動客戶端。**MCP 預設唯讀。** 需要代理儲存筆記時才加上 `--write`。[各客戶端設定及測試狀態](docs/setup.md#mcp-clients) · [Claude Code 自動回想掛鈎](docs/setup.md#automatic-recall-in-claude-code)

### 確認代理已連接

在新對話中，請代理用 `memory_search` 搜尋其資料庫內一則已知的筆記，再用 `memory_get` 按編號讀取全文。如果已允許寫入，可先在另一段對話儲存一項虛構決定。代理預設不會讀取 `example.db` 內的 Atlas 筆記。主動搜尋成功只證明代理能讀取資料，不代表自動回想已生效。[找不到筆記時怎麼辦？](docs/limitations.md#recall)

## 需要多少資源？

| 項目 | 基本設定 |
| --- | --- |
| 儲存方式 | 每個資料庫使用一個本機 SQLite 檔案 |
| 命令列工具及 MCP | Python 3.10 或以上及其標準函式庫 |
| 基本搜尋 | 毋須模型、API 金鑰或獨立資料庫伺服器 |
| MCP 伺服器記憶體 | 完成 20 次搜尋後閒置時約 29 MB，最高約 40 MB |

以上記憶體數字來自 Linux 上 5,000 則虛構短筆記的測試，不包括代理和啟動程式。選用語意搜尋時，背景程序運行期間**另需約 180 至 960 MB**，視乎所選模型。[比較模型用量](docs/assets/resources.zh-TW.svg) · [資源限制](docs/limitations.md#resources)

## 運作原理

Hermes 可在對話開始時載入置頂筆記及偏好，再按每次提問找出相關節錄。MCP 客戶端則可直接呼叫搜尋工具。

<p align="center"><img src="docs/assets/note-path.zh-TW.svg" width="580" alt="儲存決定、搜尋及排序、交出節錄、核對全文。搜尋命中不代表模型採用了該筆記。"></p>

你可以選用記憶整理功能，合併內容相近的筆記，標示過時的資料。你給予的回饋亦會影響筆記的可信程度。

即使筆記排名靠前，也可能因字數上限而未能列出。回想紀錄反映外掛交出了哪些筆記，不能證明模型採用了哪些內容。[搜尋與記錄方式](docs/how-it-works.md#read-path) · [共用資料庫時的運作流程](docs/assets/how-it-works.zh-TW.svg)

## 你的資料

**筆記存在哪裏？** 全新安裝的 Hermes 預設設定檔使用 `~/.hermes/hermind.db`。獨立 MCP 使用 `$HERMIND_DB` 或 `~/.hermind/memory.db`。沿用舊有 `decision_memory.db`、使用具名設定檔或自訂路徑時，位置可能不同。要共用筆記，請核對實際檔案和可見範圍。[預設路徑圖解](docs/assets/databases.zh-TW.svg) · [共用設定](docs/setup.md#one-memory-for-all-agents)

- **修改：** 先讀取筆記，再用 `memory_update` 提交完整的新內容。舊版本會保留在筆記歷史中。
- **忘記：** `memory_forget` 可能**毋須確認便刪除整則相連的自動摘要**，即使你曾手動改寫摘要。[先獨立另存並核對要保留的內容](docs/privacy.md#forgetting-a-note)。升級後請重新啟動桌面程式並開新對話，舊對話可能保留舊工具說明。
- **搬移：** 你可以[匯入指定格式的筆記或對話紀錄](docs/import-export.md#import)。安裝命令列工具後，`hermind export --out notes.json` 可匯出筆記，但不能取代完整資料庫備份。如需日後還原，請建立[經驗證的備份](docs/import-export.md#backup)。

## 私隱

**筆記存在本機，不代表整段對話都留在本機。** 代理可能將取出的文字傳送給模型供應商。若啟用 Hermind 的選用模型功能，文字亦可能傳送至你設定的服務。共用作業系統帳戶的人可能讀到同一批檔案。

搜尋紀錄可包含筆記編號、排名及最多 200 個字元的查詢節錄，查詢會先經過私隱過濾。[私隱資料流](docs/assets/privacy.zh-TW.svg) · [資料庫加密](docs/privacy.md#encryption) · [忘記來源的影響](docs/assets/forget.zh-TW.svg)

## 文件導覽

| 指南 | 可以查到甚麼？ |
| --- | --- |
| [安裝及設定](docs/setup.md) | 連接客戶端、共用資料庫及升級 |
| [運作原理](docs/how-it-works.md) | 排序、回饋、歷史版本及記憶整理 |
| [私隱](docs/privacy.md) | 哪些資料留在本機，哪些可能傳送到外部 |
| [匯入及匯出](docs/import-export.md) | 搬移筆記、備份及還原資料庫 |
| [使用限制](docs/limitations.md) | 排查搜尋問題及確認平台支援 |
| [代理操作指南](AGENTS.md) | 讓 AI 代理安裝並驗證 Hermind |
| [更新紀錄](CHANGELOG.md) | 查閱各版本的改動 |

## 支援及回報

Linux 和 macOS 均有測試，Windows 尚未正式支援。

[回報問題](https://github.com/fungane/hermind/issues/new/choose)時請只使用虛構例子。保安問題請[私下通報](.github/SECURITY.md)。AI 助手協助整理問題，由維護者審閱和回覆。[本專案不接受外來的 Pull Request](.github/CONTRIBUTING.md)。

## Hermind 的開發方式

Hermind 由維護者設計、審閱及測試，主要程式碼由 Claude（Anthropic）透過 Claude Code 和 Hermes Agent 編寫。本專案獨立運作，與 Nous Research、Anthropic 或其他供應商沒有隸屬關係，亦未獲其認可。

## 授權條款

Hermind 採用 [MIT 授權條款](LICENSE)。
