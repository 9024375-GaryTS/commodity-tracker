# Commodity Tracker — 完整設定指南

> **目標**：每日 00:00 自動抓取 tradingeconomics.com 的 Metals / Industrial 原物料報價，
> 寫入 Google Sheets，並以 Email 通知 fulwin@gmail.com。

---

## 目錄結構

```
commodity_tracker/
├── main.py                ← 主程式
├── config.json            ← 設定檔（需填入 API 金鑰）
├── credentials.json       ← Google Service Account 金鑰（步驟三產生）
├── requirements.txt       ← Python 套件清單
├── run.bat                ← Task Scheduler 呼叫腳本
├── task_scheduler.xml     ← Task Scheduler 匯入設定
├── commodity_tracker.log  ← 執行日誌（自動產生）
└── SETUP_GUIDE.md         ← 本說明文件
```

---

## 步驟一：安裝 Python 套件

開啟 CMD / PowerShell，切換到 `commodity_tracker` 資料夾後執行：

```bash
pip install -r requirements.txt
```

> **注意**：若系統 Python 路徑有問題，請改用：
> ```bash
> py -3 -m pip install -r requirements.txt
> ```

---

## 步驟二：建立 Google Cloud 專案並啟用 API

1. 前往 [Google Cloud Console](https://console.cloud.google.com/) 並登入。
2. 點選上方「選取專案」→「**新增專案**」，命名（如 `CommodityTracker`）並建立。
3. 左側選單選「**API 和服務** → 程式庫」。
4. 搜尋並啟用以下兩個 API：
   - `Google Sheets API` → 啟用
   - `Google Drive API` → 啟用

---

## 步驟三：建立 Service Account 並下載金鑰

1. 左側選單選「**API 和服務** → 憑證」。
2. 點「**建立憑證**」→「**服務帳戶**」。
3. 帳戶名稱任填（如 `commodity-bot`），按「建立並繼續」→「完成」。
4. 點進剛建立的服務帳戶，切換到「**金鑰**」分頁。
5. 點「**新增金鑰**」→「建立新金鑰」→選 **JSON** → 下載。
6. 將下載的 `.json` 檔案重新命名為 `credentials.json`，
   放到 `commodity_tracker/` 資料夾中。
7. **複製**服務帳戶的 Email 地址（格式：`commodity-tracker@ordinal-ally-486900-g1.iam.gserviceaccount.com`），
   後續步驟需要。

---

## 步驟四：共享 Google Sheet 給 Service Account

1. 前往 [Google Sheets](https://sheets.google.com/) 新增空白試算表，命名為
   **`Commodity Tracker`**（與 `config.json` 中 `spreadsheet_name` 一致）。
2. 點右上角「共用」，輸入步驟三複製的 **Service Account Email**，
   給予「**編輯者**」權限。
3. 取消勾選「通知人員」，按「共用」。

> **Note**：若試算表不存在，程式會自動建立，但仍需確認 Service Account
> 有 Drive 建立檔案的權限（已在步驟二啟用 Google Drive API 後自動具備）。

---

## 步驟五：設定 Gmail App Password（應用程式密碼）

> 因 Gmail 不允許直接使用帳號密碼登入 SMTP，需使用 **App Password**（16 字元）。

1. 前往 [Google 帳號安全性](https://myaccount.google.com/security)。
2. 確認已開啟「**兩步驟驗證**」（App Password 需要此功能）。
3. 在搜尋欄搜尋「**應用程式密碼**」並點進去。
4. 選擇應用程式：**其他（自訂名稱）**，輸入 `CommodityTracker`。
5. 點「**產生**」，複製產生的 **16 字元密碼**（格式：`xxxx xxxx xxxx xxxx`）。

---

## 步驟六：填寫 config.json

用記事本或 VS Code 開啟 `config.json`，填入以下值：

```json
{
  "spreadsheet_name": "Commodity Tracker",
  "sheet_name": "materials",
  "service_account_file": "credentials.json",

  "notification_email": "fulwin@gmail.com",

  "smtp_email": "你的Gmail帳號@gmail.com",
  "smtp_password": "xxxx xxxx xxxx xxxx",

  "debug_mode": false
}
```

> `smtp_password` 填入步驟五的 16 字元密碼（可含空格或去掉空格）。

---

## 步驟七：手動測試執行

```bash
# 切換到 commodity_tracker 資料夾
cd C:\YOUR_PATH\commodity_tracker

# 執行
python main.py
```

**預期結果：**
- CMD 視窗顯示 INFO 日誌，最後一行顯示 `✅ All done — XX records …`
- 開啟 Google Sheets，`materials` 分頁出現資料列
- `fulwin@gmail.com` 收到 Email 通知

**常見排錯：**

| 問題 | 解法 |
|------|------|
| `No records found` | 開啟 `debug_page.html` 確認頁面是否正常載入；網站可能有反爬措施，稍後重試 |
| `SpreadsheetNotFound` | 確認 Google Sheet 名稱與 config.json 一致，且已共用給 Service Account |
| `INVALID_ARGUMENT` (credentials) | 確認 `credentials.json` 路徑正確，且是 Service Account 金鑰 |
| SMTP 錯誤 | 確認 App Password 正確、已啟用兩步驟驗證 |

---

## 步驟八：設定 Windows Task Scheduler

### 方法 A — 匯入 XML（推薦）

1. 開啟記事本，開啟 `task_scheduler.xml`。
2. 將 `<Command>` 和 `<WorkingDirectory>` 中的 `C:\YOUR_PATH\` 改為實際路徑，
   例如：`C:\Projects\commodity_tracker\run.bat`
3. 儲存。
4. 開啟「工作排程器」（搜尋 Task Scheduler）。
5. 右側「動作」→「**匯入工作...**」→ 選擇 `task_scheduler.xml`。
6. 確認設定，按「確定」儲存。

### 方法 B — 用 PowerShell 建立（快速）

以**系統管理員**開啟 PowerShell，貼入以下指令（修改路徑後執行）：

```powershell
$action  = New-ScheduledTaskAction `
    -Execute   "C:\YOUR_PATH\commodity_tracker\run.bat" `
    -WorkingDirectory "C:\YOUR_PATH\commodity_tracker"

$trigger = New-ScheduledTaskTrigger -Daily -At "00:00"

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName "CommodityTracker" `
    -Action   $action `
    -Trigger  $trigger `
    -Settings $settings `
    -RunLevel Limited `
    -Force
```

---

## Google Sheets 欄位說明

| 欄位 | 說明 |
|------|------|
| `material_name` | 原物料名稱（如 Gold, Copper, Rubber） |
| `quotation_date` | 抓取時間（`YYYY-MM-DD HH:MM:SS`） |
| `price` | 報價數字（字串，保留原始精度） |
| `unit` | 計價單位（如 USD/t. oz, USD/MT, JPY/Kg） |

每次執行皆以 **append** 方式新增列，可在 Sheets 中建立樞紐分析表做歷史趨勢分析。

---

## 注意事項

- **tradingeconomics.com 可能有訪問限制**：若多次出現 `No records found`，
  可嘗試在 `config.json` 中設定 `"debug_mode": true`，
  查看 `debug_page.html` 分析頁面結構。
- **Gmail MCP 說明**：Claude 介面的 Gmail MCP 工具僅在對話視窗中可用，
  無法被 Python 腳本直接呼叫，因此本方案改用 Gmail SMTP + App Password 寄信。
- **備份建議**：`credentials.json` 包含 Google API 私鑰，請妥善保管，
  勿上傳至公開版控系統（GitHub 等）。
