# Wingman Global One-Click Installer v2.0
# Fixes: PI-05 (backup before overwrite), no hardcoded user path, --dry-run flag.
#
# Usage:
#   .\scripts\install-wingman.ps1              # full install
#   .\scripts\install-wingman.ps1 -DryRun      # preview changes only

param(
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Step([string]$msg, [string]$color = "Cyan") {
    Write-Host $msg -ForegroundColor $color
}

function Copy-WithBackup([string]$src, [string]$dst) {
    if (Test-Path $dst) {
        $backup = "$dst.bak"
        if ($DryRun) {
            Write-Host "  [DRY-RUN] Would backup: $dst -> $backup" -ForegroundColor DarkYellow
        } else {
            Copy-Item $dst $backup -Force
            Write-Host "  [BACKUP]  $dst -> $backup" -ForegroundColor DarkGray
        }
    }
    if ($DryRun) {
        Write-Host "  [DRY-RUN] Would copy: $src -> $dst" -ForegroundColor DarkYellow
    } else {
        Copy-Item -Path $src -Destination $dst -Force
        Write-Host "  [OK]      $dst" -ForegroundColor Green
    }
}

# Detect source root from installer location (no hardcoded user path)
$srcRoot = Split-Path -Parent $PSScriptRoot
if (!(Test-Path "$srcRoot\tools\wingman-mcp\server.py")) {
    Write-Host "[ERROR] Cannot find Wingman source root. Run from the Wingman repository." -ForegroundColor Red
    exit 1
}

$globalDir  = "$env:USERPROFILE\.wingman"
$globalBin  = "$globalDir\bin"
$globalTpl  = "$globalDir\templates"

if ($DryRun) {
    Write-Host "========================================" -ForegroundColor DarkYellow
    Write-Host "   WINGMAN INSTALLER -- DRY-RUN MODE   " -ForegroundColor DarkYellow
    Write-Host "========================================" -ForegroundColor DarkYellow
    Write-Host "Source root: $srcRoot"
    Write-Host "Install target: $globalDir"
    Write-Host ""
} else {
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "   WINGMAN GLOBAL ONE-CLICK INSTALLER  " -ForegroundColor Cyan
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host ""
}

# ------------------------------------------------------------------
# Step 1: Create directory layout
# ------------------------------------------------------------------
Write-Step "[1/5] Setting up global directory: $globalDir ..."
$dirs = @($globalDir, "$globalDir\tools\wingman-mcp", "$globalDir\scripts",
          "$globalDir\lib", $globalBin, $globalTpl)
foreach ($d in $dirs) {
    if (!(Test-Path $d)) {
        if ($DryRun) {
            Write-Host "  [DRY-RUN] Would create directory: $d" -ForegroundColor DarkYellow
        } else {
            New-Item -ItemType Directory -Path $d -Force | Out-Null
        }
    }
}
# Copy core files (with backup)
Copy-WithBackup "$srcRoot\tools\wingman-mcp\server.py"      "$globalDir\tools\wingman-mcp\server.py"
Copy-WithBackup "$srcRoot\lib\wingman_core.py"               "$globalDir\lib\wingman_core.py"
Copy-WithBackup "$srcRoot\scripts\wingman-cli.py"            "$globalDir\scripts\wingman-cli.py"
Copy-WithBackup "$srcRoot\scripts\claude-dispatch.py"        "$globalDir\scripts\claude-dispatch.py"
# Templates
Copy-WithBackup "$srcRoot\CLAUDE.md"                         "$globalTpl\CLAUDE.md"
Copy-WithBackup "$srcRoot\.agents\mesh\TASK_BOARD.md"        "$globalTpl\TASK_BOARD.md"
Copy-WithBackup "$srcRoot\.agents\mesh\STATE.json"           "$globalTpl\STATE.json"
Copy-WithBackup "$srcRoot\.agents\rules\token-efficiency.md" "$globalTpl\token-efficiency.md"
Copy-WithBackup "$srcRoot\.agents\rules\wingman-collaboration.md" "$globalTpl\wingman-collaboration.md"

# ------------------------------------------------------------------
# Step 2: Write wingman.ps1 wrapper
# ------------------------------------------------------------------
Write-Step ""
Write-Step "[2/5] Creating global CLI wrappers ..."
$ps1 = @"
param(
    [Parameter(Position=0)][string]`$Action = "status",
    [Parameter(ValueFromRemainingArguments=`$true)][string[]]`$ArgsList
)
`$globalDir = "`$env:USERPROFILE\.wingman"
if (`$Action -eq "init") {
    Write-Host "[Wingman] Initializing current directory..." -ForegroundColor Cyan
    `$meshDir       = ".agents\mesh"
    `$rulesDir      = ".agents\rules"
    `$claudeRulesDir = ".claude\rules"
    foreach (`$d in @(`$meshDir, `$rulesDir, `$claudeRulesDir)) {
        if (!(Test-Path `$d)) { New-Item -ItemType Directory -Path `$d -Force | Out-Null }
    }
    Copy-Item "`$globalDir\templates\TASK_BOARD.md" "`$meshDir\TASK_BOARD.md" -Force
    Copy-Item "`$globalDir\templates\STATE.json"    "`$meshDir\STATE.json" -Force
    Copy-Item "`$globalDir\templates\token-efficiency.md"      "`$rulesDir\token-efficiency.md" -Force
    Copy-Item "`$globalDir\templates\wingman-collaboration.md" "`$rulesDir\wingman-collaboration.md" -Force
    Copy-Item "`$globalDir\templates\token-efficiency.md" "`$claudeRulesDir\token-efficiency.md" -Force
    # Non-destructive CLAUDE.md merge
    `$wingmanBlock = "`n`n# --- WINGMAN DUAL-AGENT & TOKEN EFFICIENCY PROTOCOL ---`n"
    `$wingmanBlock += "# Generated by wingman init. Do not remove this section.`n"
    if (Test-Path "CLAUDE.md") {
        `$existing = Get-Content "CLAUDE.md" -Raw
        if (`$existing -notlike "*WINGMAN DUAL-AGENT*") {
            Add-Content "CLAUDE.md" `$wingmanBlock
            Write-Host "[OK] Wingman rules appended to existing CLAUDE.md" -ForegroundColor Green
        } else {
            Write-Host "[OK] CLAUDE.md already contains Wingman block." -ForegroundColor Green
        }
    } else {
        Copy-Item "`$globalDir\templates\CLAUDE.md" "CLAUDE.md" -Force
        Write-Host "[OK] CLAUDE.md created." -ForegroundColor Green
    }
    Write-Host "[OK] Wingman initialized in `$(Get-Location)!" -ForegroundColor Green
    exit 0
}
`$cliScript = "`$globalDir\scripts\wingman-cli.py"
`$libDir = "`$globalDir\lib"
`$env:PYTHONPATH = "`$libDir;`$env:PYTHONPATH"
python `$cliScript `$Action `$ArgsList
"@
if ($DryRun) {
    Write-Host "  [DRY-RUN] Would write: $globalBin\wingman.ps1" -ForegroundColor DarkYellow
} else {
    [System.IO.File]::WriteAllText("$globalBin\wingman.ps1", $ps1, [System.Text.Encoding]::UTF8)
    $cmdText = "@echo off`r`npowershell -ExecutionPolicy Bypass -File `"%USERPROFILE%\.wingman\bin\wingman.ps1`" %*"
    [System.IO.File]::WriteAllText("$globalBin\wingman.cmd", $cmdText, [System.Text.Encoding]::ASCII)
    Write-Host "  [OK] wingman.ps1 + wingman.cmd" -ForegroundColor Green
}

# ------------------------------------------------------------------
# Step 3: PATH (with confirmation)
# ------------------------------------------------------------------
Write-Step ""
Write-Step "[3/5] Adding Wingman to User PATH ..."
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath -notlike "*$globalBin*") {
    if ($DryRun) {
        Write-Host "  [DRY-RUN] Would add $globalBin to User PATH" -ForegroundColor DarkYellow
    } else {
        [Environment]::SetEnvironmentVariable("Path", "$userPath;$globalBin", "User")
        $env:Path = "$env:Path;$globalBin"
        Write-Host "  [OK] Added $globalBin to User PATH." -ForegroundColor Green
    }
} else {
    Write-Host "  [OK] $globalBin already in PATH." -ForegroundColor Green
}

# ------------------------------------------------------------------
# Step 4: Antigravity skills
# ------------------------------------------------------------------
Write-Step ""
Write-Step "[4/5] Installing global Antigravity Skills & Rules ..."
$geminiConfig = "$env:USERPROFILE\.gemini\config"
$geminiSkills = "$geminiConfig\skills\caveman"
$geminiRules  = "$geminiConfig\rules"
foreach ($d in @($geminiSkills, $geminiRules)) {
    if (!(Test-Path $d) -and !$DryRun) {
        New-Item -ItemType Directory -Path $d -Force | Out-Null
    }
}
Copy-WithBackup "$srcRoot\.agents\skills\caveman\SKILL.md"        "$geminiSkills\SKILL.md"
Copy-WithBackup "$srcRoot\.agents\rules\token-efficiency.md"       "$geminiRules\token-efficiency.md"
Copy-WithBackup "$srcRoot\.agents\rules\wingman-collaboration.md"  "$geminiRules\wingman-collaboration.md"

# ------------------------------------------------------------------
# Step 5: Register Claude Code MCP
# ------------------------------------------------------------------
Write-Step ""
Write-Step "[5/5] Registering Wingman MCP with Claude Code ..."
$globalClaudeDir   = "$env:USERPROFILE\.claude"
$globalClaudeMcpPath = "$globalClaudeDir\mcp.json"
$mcpServerPath = "$globalDir\tools\wingman-mcp\server.py"
$mcpConfig = @{
    mcpServers = @{
        wingman = @{
            command = "python"
            args    = @($mcpServerPath)
            env     = @{ WINGMAN_PROJECT_ROOT = "" }
        }
    }
}
if (!(Test-Path $globalClaudeDir) -and !$DryRun) {
    New-Item -ItemType Directory -Path $globalClaudeDir -Force | Out-Null
}
if ($DryRun) {
    Write-Host "  [DRY-RUN] Would write MCP config to $globalClaudeMcpPath" -ForegroundColor DarkYellow
} else {
    $mcpJson = $mcpConfig | ConvertTo-Json -Depth 5
    [System.IO.File]::WriteAllText($globalClaudeMcpPath, $mcpJson, [System.Text.Encoding]::UTF8)
    Write-Host "  [OK] MCP registered at $globalClaudeMcpPath" -ForegroundColor Green
}

Write-Host ""
if ($DryRun) {
    Write-Host "========================================" -ForegroundColor DarkYellow
    Write-Host "  DRY-RUN complete. No changes made.   " -ForegroundColor DarkYellow
    Write-Host "  Run without -DryRun to install.      " -ForegroundColor DarkYellow
    Write-Host "========================================" -ForegroundColor DarkYellow
} else {
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "   WINGMAN INSTALLATION COMPLETE!      " -ForegroundColor Green
    Write-Host "   Run: wingman init  in any project   " -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Cyan
}