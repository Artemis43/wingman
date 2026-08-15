# Wingman System Doctor v2.0
# Checks: RTK, Mesh files (content validity), Caveman skill, MCP server ping, API key.

Set-StrictMode -Version Latest

function Write-Check([string]$label) {
    Write-Host "`n[$label]" -ForegroundColor Cyan -NoNewline
}
function Write-OK([string]$msg)   { Write-Host " OK" -ForegroundColor Green; if ($msg) { Write-Host "    $msg" } }
function Write-Warn([string]$msg) { Write-Host " WARN" -ForegroundColor Yellow; Write-Host "    $msg" }
function Write-Fail([string]$msg) { Write-Host " FAIL" -ForegroundColor Red; Write-Host "    $msg" }

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "         WINGMAN SYSTEM DOCTOR v2       " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

$pass = 0; $warn = 0; $fail = 0

# --- 1. RTK ---
Write-Check "1/6 RTK (Rust Token Killer)"
if (Get-Command rtk -ErrorAction SilentlyContinue) {
    $ver = & rtk --version 2>&1
    Write-OK $ver
    $pass++
} else {
    Write-Fail "rtk not in PATH. Install: https://github.com/rtk-ai/rtk"
    $fail++
}

# --- 2. Python ---
Write-Check "2/6 Python"
if (Get-Command python -ErrorAction SilentlyContinue) {
    $pyver = & python --version 2>&1
    Write-OK $pyver
    $pass++
} else {
    Write-Fail "python not found in PATH"
    $fail++
}

# --- 3. Mesh state files (content validity) ---
Write-Check "3/6 Mesh State Files"
$tbPath  = ".agents\mesh\TASK_BOARD.md"
$stPath  = ".agents\mesh\STATE.json"
$missing = @()
if (!(Test-Path $tbPath)) { $missing += "TASK_BOARD.md" }
if (!(Test-Path $stPath))  { $missing += "STATE.json" }
if ($missing.Count -gt 0) {
    Write-Warn "Missing: $($missing -join ', '). Run: wingman init"
    $warn++
} else {
    # Validate STATE.json is parseable
    try {
        $null = Get-Content $stPath -Raw | ConvertFrom-Json
        Write-OK "TASK_BOARD.md + STATE.json present and valid"
        $pass++
    } catch {
        Write-Warn "STATE.json present but not valid JSON"
        $warn++
    }
}

# --- 4. Caveman Skill & CLAUDE.md ---
Write-Check "4/6 Caveman Skill & CLAUDE.md"
$caveman  = Test-Path ".agents\skills\caveman\SKILL.md"
$claudeMd = Test-Path "CLAUDE.md"
if ($caveman -and $claudeMd) {
    Write-OK ".agents/skills/caveman/SKILL.md + CLAUDE.md found"
    $pass++
} elseif (!$caveman -and !$claudeMd) {
    Write-Warn "Both missing. Run: wingman init"
    $warn++
} else {
    Write-Warn "Partial: caveman=$caveman, CLAUDE.md=$claudeMd. Run: wingman init"
    $warn++
}

# --- 5. MCP Server ping ---
Write-Check "5/6 MCP Server (JSON-RPC ping)"
$mcpPath = "$env:USERPROFILE\.wingman\tools\wingman-mcp\server.py"
if (!(Test-Path $mcpPath)) {
    Write-Warn "MCP server not installed at $mcpPath. Run installer."
    $warn++
} else {
    try {
        $pingMsg = '{"jsonrpc":"2.0","id":1,"method":"ping"}'
        $response = $pingMsg | python $mcpPath 2>$null
        $parsed = $response | ConvertFrom-Json -ErrorAction SilentlyContinue
        if ($parsed.result -ne $null -or $parsed.id -eq 1) {
            Write-OK "MCP server responds to JSON-RPC ping"
            $pass++
        } else {
            Write-Warn "MCP server responded but output unexpected: $response"
            $warn++
        }
    } catch {
        Write-Warn "MCP server ping failed: $_"
        $warn++
    }
}

# --- 6. API Key ---
Write-Check "6/6 Gemini API Key"
if ($env:GEMINI_API_KEY -or $env:GOOGLE_API_KEY) {
    Write-OK "GEMINI_API_KEY or GOOGLE_API_KEY is set"
    $pass++
} else {
    Write-Warn "No API key set. Gemini calls will fall back to local reasoning.`n    Set GEMINI_API_KEY=<key> to enable Gemini bridge."
    $warn++
}

# --- Summary ---
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  PASS: $pass   WARN: $warn   FAIL: $fail" -ForegroundColor $(if ($fail -gt 0) { "Red" } elseif ($warn -gt 0) { "Yellow" } else { "Green" })
Write-Host "========================================" -ForegroundColor Cyan