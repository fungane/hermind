# Hermind

[English](README.md) · [先試用](#先試用) · [安裝](#安裝) · [升級及還原](docs/setup.md#upgrades-and-downgrades) · [版本更新](https://github.com/fungane/hermind/releases)

**Hermind 讓 Hermes 和 MCP 客戶端在新對話中找回以前的決定和偏好。** 筆記儲存在自己的 SQLite 檔案中。基本搜尋可離線使用，毋須 API 金鑰，也不用另設資料庫伺服器。

一星期前，團隊為訂單和報表選了不同的資料庫。今天你還記得兩個資料庫的名稱，卻忘了哪個用在哪裏。

<p align="center"><img src="docs/assets/demo.zh-TW.svg" alt="搜尋訂單時，首項是第 1 則 PostgreSQL 筆記；改問報表，首項變成第 3 則 SQLite 筆記。" width="640"></p>

[用三則虛構筆記重做這個例子](docs/setup.md#try-a-note-without-a-client)。圖中只列每次搜尋的第一項，`#` 後面是筆記編號。英文筆記附有中英文關鍵詞，所以用中文也能找到，並非自動翻譯。

## 適合你嗎？

- **常用英文、中文或粵語提問？** 基本搜尋會比對字詞和同義詞。問法與筆記沒有共同字詞時，可選用[本機語意搜尋](docs/setup.md#semantic-search)，首次使用前須下載模型。
- **想分清「現在」和「當時」？** 在 `memory_search` 指定 `as_of`，查閱某一天有效的紀錄。
- **同時處理幾個專案？** Hermes 自動回想時，其他專案的部分對話和摘要可能排得較後。這只改變排序，並不隔離資料。[專案排序規則](docs/how-it-works.md#what-you-get)

基本命令列工具和 MCP 伺服器只需 Python 3.10 或以上及其標準函式庫。在 Linux 上以 5,000 則虛構短筆記測試，MCP 伺服器完成 20 次搜尋後，閒置時約用 29 MB 記憶體，最高約 40 MB。這不包括代理和啟動程式。選用語意搜尋時，背景程序運行期間另需約 180 至 960 MB。[資源需求](docs/limitations.md#resources)

**不適合：** 你需要代管服務、網頁介面、在同一個資料庫內為不同用戶設定權限，或為整批文件建立全文搜尋系統。Hermind 可以[匯入指定格式的筆記及對話紀錄](docs/import-export.md#import)。

## 安裝

先確認代理在哪部電腦運行。如果桌面程式連接遠端 Hermes 閘道，請在閘道所在的主機安裝外掛。交由代理安裝時，請讓它閱讀 [AGENTS.md](AGENTS.md)。

- [Hermes 外掛](#hermes-外掛)：自動回想及記錄筆記。
- [MCP 客戶端](#mcp-客戶端)：讓 Claude Code、Codex 等按需要搜尋，預設唯讀。
- [先試用](#先試用)：使用臨時資料庫自測，毋須連接代理。

**找不到另一個代理的筆記？** 全新安裝時，Hermes 預設設定檔和 MCP 各用一個檔案。若指定過 `db_path`、`$HERMIND_DB` 或 `--db`，或沿用舊資料庫，請先核對實際路徑及可見範圍。[預設路徑圖解](docs/assets/databases.zh-TW.svg) · [共用設定](docs/setup.md#one-memory-for-all-agents)

### 先試用

```bash
git clone --branch v1.1.4 --depth 1 https://github.com/fungane/hermind.git
cd hermind
python3 hermind_cli.py selftest --json
```

看到 `"ok": true`，代表 MCP 伺服器已在臨時資料庫通過測試，並不代表你的代理已經連接。你可以[試存及搜尋示例筆記](docs/setup.md#try-a-note-without-a-client)，或按需要選擇以下其中一種方式。以下指令都在同一個原始碼目錄執行。

### Hermes 外掛

請使用 Hermes 的 Python 環境。若 `config.yaml` 並非空白，須備有 PyYAML。若使用具名設定檔，預覽和安裝指令均須加上 `--profile NAME`；首次啟用則使用 `hermes -p NAME config set memory.provider hermind`。

```bash
python3 hermind_cli.py install-hermes --dry-run --json
```

**如 `skipped` 為 `true`、`ok` 為 `false`，或安裝目標不符，請先停止。** 如果確認是首次安裝到預設設定檔，才執行：

```bash
python3 hermind_cli.py install-hermes --json
```

確認安裝結果的 `ok` 為 `true`、沒有跳過，且 `verify.files_identical` 為 `true` 後，記下原有的記憶供應者，再執行 `hermes config set memory.provider hermind`，然後重新啟動閘道和桌面程式。已安裝的用戶請看[升級及還原指引](docs/setup.md#upgrades-and-downgrades)。

### MCP 客戶端

```bash
python3 hermind_cli.py config claude-code --source checkout --json
```

將 `claude-code` 換成你的客戶端名稱，例如 `codex`。產生設定後，還要按照輸出套用設定，再重新啟動客戶端。預設只可讀取筆記；需要代理儲存筆記時才加上 `--write`。[各客戶端設定及測試狀態](docs/setup.md#mcp-clients) · [Claude Code 自動回想掛鈎](docs/setup.md#automatic-recall-in-claude-code)

### 確認代理已連接

在新對話中，請代理用 `memory_search` 搜尋一則已知的測試筆記，再用 `memory_get` 按編號讀取全文。如果已允許寫入但沒有測試筆記，可以先在另一段對話儲存一項虛構決定。主動搜尋成功，只能證明代理讀得到資料，不能證明每次提問都會自動回想。[找不到筆記時怎麼辦？](docs/limitations.md#recall)

## 運作原理

Hermes 可在對話開始時載入置頂筆記及偏好，再按每次提問找出相關節錄。MCP 客戶端則可直接呼叫搜尋工具。[查看共用資料庫時的運作流程](docs/assets/how-it-works.zh-TW.svg) · [回想成效的量度方法](docs/how-it-works.md#how-well-does-it-recall)

## 你的資料

筆記在本機儲存，代理仍可能將取出的文字傳送給模型供應商。共用作業系統帳戶的人亦可能讀到同一批檔案。[私隱及加密](docs/privacy.md)

- **改變了決定？** 使用 `memory_update` 提交完整的新內容。[搜尋原理](docs/how-it-works.md#read-path)
- **想忘記一則筆記？** `memory_forget` 不一定會要求確認。忘記受追蹤的來源時，相連的自動摘要會整則刪除，即使你已改寫全文。升級後請重新啟動桌面程式並開啟新對話，舊對話可能保留舊工具說明。[先另存要保留的內容](docs/privacy.md#forgetting-a-note)。
- **想搬走筆記？** 安裝命令列工具後，`hermind export --out notes.json` 可以匯出筆記，但不能取代完整資料庫備份。如需日後還原，請建立[經驗證的備份](docs/import-export.md#backup)。

**圖解**

[記憶流程](docs/assets/note-path.zh-TW.svg) · [日期查詢](docs/assets/as-of.zh-TW.svg) · [私隱資料流](docs/assets/privacy.zh-TW.svg) · [忘記來源](docs/assets/forget.zh-TW.svg) · [語意搜尋用量](docs/assets/resources.zh-TW.svg)

## 支援及回報

Linux 和 macOS 均有測試，Windows 尚未正式支援。[已知限制](docs/limitations.md) · [更新紀錄](CHANGELOG.md)

[回報問題](https://github.com/fungane/hermind/issues/new/choose)時只使用虛構例子。保安問題請[私下通報](.github/SECURITY.md)。AI 助手協助整理問題，由維護者審閱和回覆。[本專案不接受外來的 Pull Request](.github/CONTRIBUTING.md)。

Hermind 由維護者設計、審閱及測試，主要程式由 Claude（Anthropic）透過 Claude Code 和 Hermes 編寫。本專案獨立運作，與 Nous Research、Anthropic 或其他供應商沒有隸屬關係，亦未獲其認可。[MIT 授權](LICENSE)。
