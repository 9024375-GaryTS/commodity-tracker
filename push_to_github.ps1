# =============================================================
#  Commodity Tracker — GitHub 初始上傳腳本
#  執行方式（以系統管理員開啟 PowerShell）：
#    cd C:\Users\GaryTseng\Claude_Desktop\commodity_tracker
#    Set-ExecutionPolicy -Scope Process Bypass
#    .\push_to_github.ps1
# =============================================================

$GITHUB_USER = "9024375-GaryTS"
$REPO_NAME   = "commodity-tracker"
$BRANCH      = "main"

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Commodity Tracker — GitHub 上傳腳本  " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ── 1. 取得 GitHub Personal Access Token ─────────────────────
Write-Host "請先在 GitHub 產生 PAT（Classic）：" -ForegroundColor Yellow
Write-Host "  https://github.com/settings/tokens/new" -ForegroundColor DarkGray
Write-Host "  Scopes：勾選  repo  （全部）" -ForegroundColor DarkGray
Write-Host ""
$PAT = Read-Host "貼上 PAT（輸入時不顯示）" -AsSecureString
$PAT_Plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($PAT)
)

if (-not $PAT_Plain) {
    Write-Host "❌ PAT 不可為空，已取消。" -ForegroundColor Red
    exit 1
}

# ── 2. 切換到腳本所在目錄 ────────────────────────────────────
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $ScriptDir
Write-Host "工作目錄：$ScriptDir" -ForegroundColor DarkGray

# ── 修正 Git safe.directory（跨擁有者問題）──────────────────
#    .git 若由其他程序（如 Linux VM）建立，Windows git 會拒絕操作。
#    先加入 safe.directory 例外，若仍有問題則刪除舊 .git 重新 init。
git config --global --add safe.directory $ScriptDir.Replace("\", "/") 2>$null
Write-Host "  ℹ️  已加入 safe.directory 例外" -ForegroundColor DarkGray

# 測試 git 是否可正常存取此目錄
$gitTest = git -C $ScriptDir rev-parse --git-dir 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "  ⚠️  偵測到 .git 擁有權衝突，刪除舊 .git 並重新初始化 ..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force ".git" -ErrorAction SilentlyContinue
    Write-Host "  ✅ 舊 .git 已刪除" -ForegroundColor Green
}

# ── 3. 驗證 .gitignore（直接讀檔比對，不依賴 git check-ignore）──
Write-Host ""
Write-Host "▶ 驗證 .gitignore 設定 ..." -ForegroundColor Cyan

if (-not (Test-Path ".gitignore")) {
    Write-Host "  ❌ .gitignore 不存在！已強制停止。" -ForegroundColor Red
    exit 1
}

$gitignoreContent = Get-Content ".gitignore" -Raw
$sensitive = @("credentials.json","config.json")

foreach ($f in $sensitive) {
    # Check if the exact filename appears as a pattern line in .gitignore
    $escaped   = [Regex]::Escape($f)
    $isIgnored = $gitignoreContent -match "(?m)^\s*$escaped\s*$"
    if ($isIgnored) {
        Write-Host "  ✅ $f 已列在 .gitignore" -ForegroundColor Green
    } else {
        Write-Host "  ❌ $f 未出現在 .gitignore！請先加入排除規則後重試。" -ForegroundColor Red
        exit 1
    }
}

# ── 4. Git init ──────────────────────────────────────────────
Write-Host ""
Write-Host "▶ 初始化 Git 倉庫 ..." -ForegroundColor Cyan

if (-not (Test-Path ".git")) {
    git init -b $BRANCH | Out-Null
    Write-Host "  ✅ git init 完成" -ForegroundColor Green
} else {
    Write-Host "  ℹ️  .git 已存在，跳過 init" -ForegroundColor DarkGray
    git checkout -B $BRANCH 2>$null
}

git config user.name  $GITHUB_USER
git config user.email "$GITHUB_USER@users.noreply.github.com"

# ── 確保機敏檔若已被 track，立即從 index 中移除 ──────────────
Write-Host ""
Write-Host "▶ 確保機敏檔未進入 Git index ..." -ForegroundColor Cyan
foreach ($f in $sensitive) {
    git rm --cached $f 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  🗑️  已從 index 移除（檔案本身保留）：$f" -ForegroundColor Yellow
    }
}

# ── 5. Stage & Commit ────────────────────────────────────────
Write-Host ""
Write-Host "▶ 暫存檔案 ..." -ForegroundColor Cyan
git add .

$status = git status --short
if ($status) {
    Write-Host "  即將提交以下檔案：" -ForegroundColor DarkGray
    $status | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    git commit -m "feat: initial commit - commodity tracker (Metals & Industrial)"
    Write-Host "  ✅ Commit 完成" -ForegroundColor Green
} else {
    Write-Host "  ℹ️  無新變更需要提交" -ForegroundColor DarkGray
}

# ── 6. 建立 GitHub Repo（若不存在）──────────────────────────
Write-Host ""
Write-Host "▶ 在 GitHub 建立 Repo：$GITHUB_USER/$REPO_NAME ..." -ForegroundColor Cyan

$headers = @{
    "Authorization" = "Bearer $PAT_Plain"
    "Accept"        = "application/vnd.github+json"
    "X-GitHub-Api-Version" = "2022-11-28"
}
$body = @{
    name        = $REPO_NAME
    description = "Daily commodity price tracker (Metals & Industrial) — tradingeconomics.com → Google Sheets"
    private     = $false
    auto_init   = $false
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod `
        -Uri    "https://api.github.com/user/repos" `
        -Method POST `
        -Headers $headers `
        -Body   $body `
        -ContentType "application/json" `
        -ErrorAction Stop

    Write-Host "  ✅ Repo 建立成功：$($response.html_url)" -ForegroundColor Green
    $repoUrl = $response.clone_url
}
catch {
    $errBody = $_.ErrorDetails.Message | ConvertFrom-Json -ErrorAction SilentlyContinue
    if ($errBody.errors.message -like "*already exists*") {
        Write-Host "  ℹ️  Repo 已存在，直接 push" -ForegroundColor DarkGray
        $repoUrl = "https://github.com/$GITHUB_USER/$REPO_NAME.git"
    } else {
        Write-Host "  ❌ 建立 Repo 失敗：$($_.Exception.Message)" -ForegroundColor Red
        Write-Host "     $($errBody | ConvertTo-Json)" -ForegroundColor Red
        exit 1
    }
}

# ── 7. Set remote & Push ─────────────────────────────────────
Write-Host ""
Write-Host "▶ 設定 Remote 並 Push ..." -ForegroundColor Cyan

# Embed PAT into URL for authentication
$authUrl = $repoUrl -replace "https://", "https://$($GITHUB_USER):$($PAT_Plain)@"

$existingRemote = git remote get-url origin 2>&1
if ($LASTEXITCODE -eq 0) {
    git remote set-url origin $authUrl | Out-Null
} else {
    git remote add origin $authUrl | Out-Null
}

git push -u origin $BRANCH
if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "  ✅ Push 成功！" -ForegroundColor Green
    Write-Host ""
    Write-Host "  🔗 Repo URL：https://github.com/$GITHUB_USER/$REPO_NAME" -ForegroundColor Cyan
} else {
    Write-Host "  ❌ Push 失敗，請確認 PAT 有 repo 權限並重試。" -ForegroundColor Red
    exit 1
}

# ── 8. 清除 PAT from remote URL（安全）──────────────────────
git remote set-url origin "https://github.com/$GITHUB_USER/$REPO_NAME.git"

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  完成！已清除 remote URL 中的 PAT。   " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
