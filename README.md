<div align="center">

```
╦ ╦┬┌┐┌┌─┐┌┬┐┌─┐┌┐┌
║║║│││││ ┬│││├─┤│││
╚╩╝┴┘└┘└─┘┴ ┴┴ ┴┘└┘
```

**Your AI agents. One shared brain.**

A dual-agent coordination framework for [Antigravity IDE](https://deepmind.google/) and [Claude Code](https://claude.ai/download) with built-in token optimization.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8+-3776AB.svg)](https://python.org)
[![Tests](https://img.shields.io/badge/Tests-14%2F14%20passing-brightgreen.svg)](#testing)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-success.svg)](requirements.txt)

</div>

---

## The Problem

You have **two powerful AI coding agents** — Antigravity IDE (GUI) and Claude Code (terminal). But they can't talk to each other. They overwrite each other's work. They waste tokens repeating themselves. There's no shared task list, no coordination, no awareness of what the other is doing.

## The Solution

**Wingman** gives them a shared brain:

- **Shared Task Board** — Both agents claim, complete, and track tasks through a single file-locked ledger
- **MCP Bridge** — Claude Code can call Gemini and manage tasks via MCP tools
- **Token Savings** — RTK compresses shell output (43% measured), Caveman compresses prompts (~65%)
- **Circuit Breaker** — Automatic failover when API quotas are hit

---

## Quick Start

### Install (one command)

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/Artemis43/wingman/main/install.ps1 | iex
```

**From source:**
```powershell
git clone https://github.com/Artemis43/wingman.git
cd wingman
.\scripts\install-wingman.ps1
```

### Initialize a project

```powershell
cd your-project
wingman init
```

That's it. Both Antigravity IDE and Claude Code now share a task board, follow token-efficiency rules, and can coordinate work in that project.

---

## Usage

### CLI Commands

```powershell
wingman status                              # View task board + state
wingman stats                               # Token savings dashboard
wingman claim W-03 Claude "Working on auth" # Claim a task
wingman complete W-03 "Auth refactored"     # Mark a task done
wingman add-task "Write unit tests" Claude   # Create a new task
wingman history                              # View activity log
wingman rtk "git diff --stat"               # Run command via RTK compression
```

### MCP Tools (auto-available to Claude Code)

| Tool | Description |
|---|---|
| `wingman_ask_gemini` | Query Gemini Flash/Pro with circuit breaker failover |
| `wingman_rtk_exec` | Run shell commands compressed through RTK |
| `wingman_mesh_status` | Get task counts, circuit breaker state, project state |
| `wingman_task_claim` | Atomically claim a task (file-locked) |
| `wingman_task_complete` | Mark a task done + append to activity log |

### Dispatch Claude from Antigravity IDE

```powershell
python scripts/claude-dispatch.py --prompt "Fix lint errors in auth.py" --task-id W-05 --json
```

Spawns a headless `claude -p` subprocess, auto-claims the task, and auto-completes it on success.

---

## How It Works

```
  ┌──────────────────────┐         ┌──────────────────────┐
  │   Antigravity IDE    │         │     Claude Code       │
  │   (GUI Agent)        │         │     (Terminal Agent)  │
  └──────────┬───────────┘         └───────────┬──────────┘
             │                                 │
             │     reads rules & skills        │    JSON-RPC stdio
             │◄──────────────────────────────► │◄──► MCP Server
             │                                 │     (server.py)
             │                                 │
             │         ┌─────────────────────┐ │
             └────────►│  Shared Blackboard  │◄┘
                       │  .agents/mesh/      │
                       │  ┌────────────────┐ │
                       │  │ TASK_BOARD.md  │ │  ◄── file-locked R/W
                       │  │ STATE.json     │ │  ◄── auto-updated
                       │  │ ACTIVITY_LOG   │ │  ◄── append-only audit trail
                       │  └────────────────┘ │
                       └─────────────────────┘
```

### The 4 Integration Layers

| # | Layer | File | What It Does |
|---|---|---|---|
| 1 | **MCP Tool Bridge** | `tools/wingman-mcp/server.py` | Claude Code calls Gemini, RTK, and task ops via JSON-RPC |
| 2 | **CLI Subprocess Bridge** | `scripts/wingman-cli.py` | Human-friendly terminal commands for task management |
| 3 | **Reverse Delegation** | `scripts/claude-dispatch.py` | IDE spawns headless Claude for subtasks |
| 4 | **Shared Blackboard** | `.agents/mesh/` | Both agents read/write the same task board on disk |

---

## Token Optimization Stack

| Layer | Tool | Savings | Method |
|---|---|---|---|
| **Shell output** | [RTK](https://github.com/rtk-ai/rtk) | **43% measured** | Compresses git, test, and build output before it reaches the AI |
| **Prompt density** | [Caveman Protocol](https://github.com/JuliusBrussee/caveman) | **~65% estimated** | Strips filler words and pleasantries from AI responses |
| **API cost** | Prompt Cache Anchoring | **up to 90% discount** | Static system rules at byte-zero maximize provider cache hits |
| **Quota protection** | Circuit Breaker | **prevents cascading 429s** | Auto-trips on rate limits, falls back to local reasoning |

---

## Project Structure

```
wingman/
├── lib/
│   └── wingman_core.py          # Shared logic: file-locked task ops, circuit breaker, counting
├── tools/
│   └── wingman-mcp/
│       └── server.py            # Zero-dependency MCP server (5 tools, JSON-RPC stdio)
├── scripts/
│   ├── wingman-cli.py           # CLI: status, stats, claim, complete, add-task, history
│   ├── claude-dispatch.py       # Headless Claude subprocess launcher
│   ├── install-wingman.ps1      # Local installer (backup + dry-run support)
│   └── wingman-doctor.ps1       # 6-step health check
├── .agents/
│   ├── mesh/
│   │   ├── TASK_BOARD.md        # Shared task ledger (template)
│   │   └── STATE.json           # Machine-readable state (auto-updated)
│   ├── rules/
│   │   ├── token-efficiency.md  # RTK + prompt compression rules
│   │   └── wingman-collaboration.md  # Dual-agent protocol
│   └── skills/
│       └── caveman/
│           └── SKILL.md         # Caveman terse-response protocol
├── tests/
│   └── test_wingman_core.py     # 14 unit tests
├── install.ps1                  # Remote one-liner installer
├── CLAUDE.md                    # Claude Code root instructions
├── LICENSE                      # MIT
└── requirements.txt             # Zero external dependencies
```

---

## Testing

```powershell
pip install pytest
pytest tests/ -v
```

```
tests/test_wingman_core.py::TestCountTasks::test_ignores_header_text PASSED
tests/test_wingman_core.py::TestCountTasks::test_correct_totals PASSED
tests/test_wingman_core.py::TestCountTasks::test_claimed_counting PASSED
tests/test_wingman_core.py::TestClaimTask::test_claim_modifies_file PASSED
tests/test_wingman_core.py::TestClaimTask::test_claim_nonexistent_task PASSED
tests/test_wingman_core.py::TestClaimTask::test_claim_already_done_task PASSED
tests/test_wingman_core.py::TestClaimTask::test_claim_idempotent_same_agent PASSED
tests/test_wingman_core.py::TestCompleteTask::test_complete_ready_task PASSED
tests/test_wingman_core.py::TestCompleteTask::test_complete_claimed_task PASSED
tests/test_wingman_core.py::TestCompleteTask::test_complete_nonexistent_task PASSED
tests/test_wingman_core.py::TestCircuitBreaker::test_circuit_starts_closed PASSED
tests/test_wingman_core.py::TestCircuitBreaker::test_trip_persists_to_disk PASSED
tests/test_wingman_core.py::TestCircuitBreaker::test_circuit_resets_after_cooldown PASSED
tests/test_wingman_core.py::TestCircuitBreaker::test_circuit_stays_open_during_cooldown PASSED

14 passed in 0.27s
```

---

## Health Check

```powershell
wingman doctor
# or
powershell -File scripts/wingman-doctor.ps1
```

Checks: RTK installation, Python version, mesh file validity, Caveman skill, MCP server ping, and Gemini API key.

---

## Requirements

- **Python 3.8+** (zero external pip packages)
- **Windows 10/11** (PowerShell 5.1+) — Linux/macOS support planned
- **Optional**: [RTK](https://github.com/rtk-ai/rtk) for shell compression, [Claude Code CLI](https://claude.ai/download) for dispatch layer

---

## Contributing

1. Fork the repo
2. Create a feature branch (`git checkout -b feat/my-feature`)
3. Run tests (`pytest tests/ -v`)
4. Commit and open a PR


---

## License

[MIT](LICENSE) — use it, fork it, ship it.