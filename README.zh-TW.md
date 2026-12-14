<div align="center">

# Hermind

**給 AI agent 用的長期記憶，全部存在你電腦上的一個 SQLite 檔。**

決定、偏好和事實會跨 session 保留；就算你換了說法問，用英文、中文或廣東話，都找得回來。不需要伺服器、不需要雲端帳戶、
不需要 LLM 或 API key。最先為 [Hermes](https://github.com/NousResearch/hermes-agent) 而做；任何支援 MCP 的 agent
都可以共用同一批筆記。

[English](README.md) · 繁體中文

![version](https://img.shields.io/badge/version-1.1.3-blue) ![python](https://img.shields.io/badge/python-3.10%2B-blue)
![deps](https://img.shields.io/badge/runtime%20deps-stdlib%20only-green) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

</div>

---

## 它做甚麼

第一天，agent 記下一個決定（它自己記，或者你叫它記）。一星期後，在新的 session：

<p align="center"><img src="docs/assets/demo.zh-TW.svg" alt="一星期後的新 session：用廣東話問訂單之前揀了哪個資料庫，memory_search 第一條返回 PostgreSQL 的決定，第二條是關係較弱的報價單筆記。" width="760"></p>

這是一個只有三則筆記、只用字詞搜尋的全新資料庫的真實輸出。問題和筆記完全沒有共同字詞時仍然可能找不到；選用的
[語意搜尋](docs/setup.md#semantic-search)用本機模型補回大部分（下載一次，不需要 API key）。

**1.1.3** 在 `memory_forget` 的工具說明加入提示，交代刪除可追蹤來源對已編輯摘要的影響。資料庫格式維持第 6 版。
[更新紀錄、升級及降級步驟](CHANGELOG.md#113)

**在 1.1.2 版中，**編輯會保留指定的英文字母大小寫。使用可見的已合併筆記編號編輯時，
結果會傳回現行筆記的編號。查閱歷史版本時會按各版本的有效期選取。要求忘記筆記會從資料庫移除相連的編輯紀錄及可追蹤來源的衍生摘要。
本版亦改進匯出寫入、備份保留及安裝檢查。CLI 和 MCP 的基本執行環境只需 Python 標準函式庫，可離線運作，資料庫結構版本為 6。[更新紀錄](CHANGELOG.md#112)

**1.1.1 的私隱修補：**匯入 Hermind 自身的 JSON 時，指定欄位會移除標記為私密的文字。預覽和套用報告會說明哪些欄位無效及如何處理，但不引用原值。現有紀錄不會被改寫。批次工具及模型請求的修補見[更新紀錄](CHANGELOG.md#111)（英文）。

## 安裝

下載 `v1.1.3` 版原始碼，再在該目錄執行下方的安裝指令。

```bash
git clone --branch v1.1.3 --depth 1 https://github.com/fungane/hermind.git
cd hermind
```

如由代理代為設定，請提供安裝手冊。[AGENTS.md](AGENTS.md)（英文）

**Hermes 代理**（自動回想及記錄，附設審核佇列）

若所選設定檔的 `config.yaml` 不是空白，安裝、預覽及還原都須使用備有 PyYAML 的本機 Hermes Python 環境，以驗證該檔案。

```bash
python3 hermind_cli.py install-hermes --dry-run --json
python3 hermind_cli.py install-hermes --json
hermes config set memory.provider hermind          # 僅首次啟用時執行，然後重新啟動閘道及桌面程式
```

如使用具名設定檔，兩條安裝指令均須加上 `--profile NAME`，並以 `hermes -p NAME config set ...` 設定。安裝程式會在
替換外掛前檢查現有資料庫的副本，升級時亦會列出還原指令。[設定及還原](docs/setup.md#hermes-plugin)（英文）

**Claude Code、Cursor、Codex 及其他 MCP 客戶端**

```bash
python3 hermind_cli.py config claude-code --source checkout --json
python3 hermind_cli.py selftest --json
```

把 `claude-code` 換成所用的客戶端名稱，再套用輸出的設定。加上 `--write` 可允許儲存筆記。MCP 伺服器會回應代理的工具呼叫。
Claude Code 亦可選用[回想掛鈎](docs/setup.md#automatic-recall-in-claude-code)，在每次提問前搜尋筆記。較早的檢查涵蓋 Claude Code
及官方 MCP TypeScript SDK，其餘設定範例依照各客戶端的文件編寫。[MCP 客戶端](docs/setup.md#mcp-clients)（英文）

也可直接在測試資料庫內儲存及搜尋一則筆記：

```bash
python3 hermind_cli.py remember --db ./example.db "Atlas 的訂單用 PostgreSQL" --keywords "orders database 訂單 資料庫"
python3 hermind_cli.py search --db ./example.db "訂單用哪個資料庫"
```

下文的 `hermind` 指已安裝套件所提供的指令。在原始碼目錄可改用 `python3 hermind_cli.py`。
本機 wheel 套件與客戶端的設定指令見[安裝說明](docs/setup.md#install)（英文）。

## 你的資料

| 途徑 | 資料庫 |
|---|---|
| MCP 伺服器及 `hermind remember/search` | `~/.hermind/memory.db`（或 `$HERMIND_DB`） |
| Hermes 外掛 | 每個 Hermes profile 裏的 `hermind.db`，例如 `~/.hermes/hermind.db` |

兩個途徑用不同的檔案，除非你指定同一個（`hermind config CLIENT --db-from-profile NAME`）。每個途徑各用一個 SQLite 資料庫。共用作業系統帳戶的人不能靠檔案權限互相隔離。連接的 agent 可能把召回的內容傳給模型供應商。[私隱說明](docs/privacy.md)（英文）

**初次安裝後怎樣確認？** 若安裝程式顯示 `"skipped": true`，代表外掛並未安裝，請先核對設定檔，不要切換記憶供應者。重新啟動後，儲存一則虛構資料，在新對話詢問。若答案錯誤，先在同一設定檔用 `memory_search` 和 `memory_get` 核對，避免重複儲存。上面的命令列示例另用一個檔案；編輯和忘記是 agent 工具，並非命令列子指令。

- **匯出**筆記及歷史紀錄可用 `hermind export --out notes.json`，亦可選用 JSONL 或 Markdown 格式。
  檔案會在寫入完成後逐一發佈。若 Markdown 匯出中途失敗，資料夾可能保留較早完成的檔案。
- **匯入** Markdown 資料夾、Claude Code、ChatGPT 或 Claude 的匯出檔、指示檔案或另一個 Hermind：`hermind import SOURCE`
  先預覽，`--apply` 先備份再匯入，`--revert` 可以撤回。
- **編輯**請用 `memory_update`，並提交完整替換文字，包括須保留的細節。後續操作請使用傳回的筆記編號。
  `memory_get` 可顯示編輯紀錄，`as_of` 可查閱指定日期有效的版本。
- **忘記前**，請先告知使用者，忘記任一可追蹤來源會刪除整則產生的摘要，即使曾以無關文字完整替換亦然。
  提示供代理參考，`memory_forget` 可直接執行，毋須確認。如要保留無關的編輯內容，請先另存為獨立筆記，並核對新編號及內容。
  升級並重啟 Desktop 後，請先開啟**全新對話**再忘記筆記。繼續舊對話可能會沿用舊版工具說明。
  可在本機執行 `hermind audit-db --help` 核對提示，或在原始碼目錄執行 `python3 hermind_cli.py audit-db --help`。
  Hermes 內建 `memory_forget`，MCP 須加上 `--write --tools search,get,remember,update,forget`。
  如操作涉及可見範圍以外的筆記，MCP 會拒絕。客戶端的對話紀錄、以往的匯出檔及備份仍可能載有相關文字。
  [備份及另存步驟](docs/privacy.md#forgetting-a-note)（英文）
- **備份**應在更換程式或資料前進行。資料庫結構升級保留最新三份升級備份。手動封存則按來源資料庫各自保留，
  即使共用同一目的地亦然。[匯入、匯出及備份](docs/import-export.md)（英文）

### 專案

使用 Hermes 外掛時，每則筆記都會記住它是在哪個專案寫下的，也就是該次工作階段的工作目錄（你的家目錄、檔案系統根目錄，
以及放着多個專案的上層資料夾，都算沒有專案）。專案只存在資料庫內部，不會出現在任何結果中，也不會被匯出。

- **有甚麼改變：**自動回憶時，在另一個專案寫下的 `chat` 和 `summary` 筆記排名較低（乘以 0.5；開啟語意搜尋時，同時出現在向量結果的筆記會再乘一次，合計 0.25），但不會被隱藏。釘選的筆記、
  你打開過或確認過的筆記，以及技術事實、決定和偏好，一律不會被降低。沒有專案的工作階段或筆記也不會被降低；明確的搜尋
  （`memory_search`、`hermind search`、MCP 伺服器）完全不變。
- **設定**（`plugins.hermind`）：`project_penalty`（`0.5`；設為 `1.0` 即關閉）和 `project_penalty_kinds`（`chat,summary`）。
- **升級前寫下的筆記**沒有專案。你可以用一個對照檔為它們補上；這個檔案由你自己產生（Hermind 不會讀取 Hermes 自己的資料庫），
  內容是工作階段編號對應工作目錄：

  ```
  echo '{"20260301_093000_ab12cd": "/home/you/work/atlas"}' > projects.json
  hermind import-projects projects.json --dry-run     # 只顯示數字，不寫入任何東西，連備份也不做
  hermind import-projects projects.json               # 先備份，再為沒有專案的筆記補上
  ```

  只有沒有專案的筆記會被補上，資料庫內其他一切都不變。可以隨時再執行一次。

## 為甚麼用 Hermind

| | |
|---|---|
| **一個檔，不用常駐程式** | 沒有資料庫伺服器、沒有背景服務、沒有帳戶。5,000 則筆記時一次搜尋約 20 毫秒 |
| **英文、中文、廣東話** | 三種語言都有同義詞組，繁簡互通；另有選用的本機語意搜尋（四種模型大小，52 至 568 MB），處理和筆記沒有共同字詞的問題 |
| **記得甚麼時候是真的** | 新事實會取代舊事實，但不刪除舊的；`as_of` 答得到「九月時我們用甚麼？」。每次合併都可以還原 |
| **預設保護私隱** | 完全離線可用。拒收密碼、金鑰一類內容，`<private>` 裏的文字永不儲存，選用的 LLM 呼叫前會遮蔽個人資料，有風險的 agent 寫入會等你審核，檔案可以加密 |

**適合：**你在自己的機器上跑 agent，想把它們的記憶放在一個自己讀得到、備份得到、搬得走的檔案，又不想多跑一個服務。
**不適合：**你需要託管服務、一個資料庫內分多個用戶權限、文件匯入或網頁介面。

## 有多輕？

在 Linux 上用 5,000 則虛構的短筆記實測；實際數字會隨筆記長度而變。

| | |
|---|---|
| MCP 伺服器做完 20 次搜尋後 | 閒置約 29 MB 記憶體，尖峰約 40 MB |
| 資料庫 | 每 5,000 則短筆記約 6 MB |
| 選用的語意搜尋（獨立的 worker，閒置 5 分鐘後自動結束） | 運行時約 180 至 960 MB 記憶體，視乎模型 |

以上 MCP 數字只計 Python 伺服器程序。用 `uvx` 啟動會多用約 30 MB。[MCP 客戶端設定](docs/setup.md#mcp-clients)（英文）

## 運作原理

<p align="center"><img src="docs/assets/how-it-works.zh-TW.svg" alt="Hermind 的運作：每次提問前回想、每次回覆後記錄、選用的夜間整理，其他 agent 經 MCP 伺服器使用同一個 SQLite 檔。" width="760"></p>

在 Hermes，agent 會得到十個工具：`memory_remember`、`memory_search`、`memory_get`、`memory_related`（包括 `timeline`
和 `as_of`）、`memory_update`、`memory_feedback`、`memory_forget`、`memory_list`、`memory_review` 和 `memory_reflect`。
MCP 伺服器預設只列出四個唯讀工具，加 `--write` 有六個，其餘要指名才有。
[docs/how-it-works.md](docs/how-it-works.md)（英文）講解資料模型、搜尋與排序，以及召回表現。簡單講：在公開的
LongMemEval-S（470 條英文問題）上，單靠字詞搜尋，正確的 session 有 96.4% 排在頭 5 位；以一個人的真實筆記問 54 條
廣東話及英文日常問題，正確筆記排在頭 5 位的，字詞搜尋有 42 條，加上語意搜尋有 49 條。這只是一個用戶的資料，只供參考，不是保證。

## 私隱

筆記留在你機器上的檔案裏；沒有人會收到，包括作者。除非你自己開啟，否則不會有東西離開你的機器：你為選用工具設定的
LLM 端點（預設關閉）、語意搜尋的一次性模型下載，以及你的 MCP 客戶端送去它自己模型供應商的內容。靠規則找個人資料會漏掉
不常見的格式，儲存的文字也仍然可能帶有提示注入；兩者都只是減少，不是消除。完整清單和加密指南見
[docs/privacy.md](docs/privacy.md)（英文）。

如發現保安漏洞，請在 GitHub 私下回報。如未能開啟表格，請按保安政策索取私下回報渠道。
[私下回報表格](https://github.com/fungane/hermind/security/advisories/new) · [保安政策](.github/SECURITY.md)（英文）

## 文件

| | |
|---|---|
| [docs/setup.md](docs/setup.md) | 安裝途徑、每個 MCP 客戶端、Hermes 外掛設定、語意搜尋、選用的 LLM 工具 |
| [docs/import-export.md](docs/import-export.md) | 匯入、匯出、備份 |
| [docs/privacy.md](docs/privacy.md) | 儲存甚麼、甚麼可能離開機器、加密 |
| [docs/how-it-works.md](docs/how-it-works.md) | 資料模型、搜尋與排序、每個工具、召回測量 |
| [docs/limitations.md](docs/limitations.md) | 還未做得好的地方 |
| [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md) | 代理安裝手冊（英文）及版本紀錄 |

## 狀態與支援

**早期版本，只有一個人每天在用，所以預計會有 bug。** 每次發佈前都會在 Linux 和 macOS 跑測試；暫時不支援 Windows。
請用 issue 表格回報問題（表格會問需要的資料，並提醒你不要貼真實筆記）。Issue 會先由 AI 助手看，它可能會起草修正；
每個回覆都由維護者審閱後親自發出，所以可能要等幾天。請開 issue，不要開 pull request：不接受外來的 pull request
（[CONTRIBUTING.md](.github/CONTRIBUTING.md)，英文）。

Hermind 由維護者設計，主要由 Claude（Anthropic）透過 Claude Code 和 Hermes agent 編寫，再由維護者審閱和測試。測試資料
全部是虛構的。這是獨立項目，並非由 Nous Research、Anthropic 或任何與它一起使用的產品製作、認可或附屬。

## 授權

MIT，見 [LICENSE](LICENSE)。
