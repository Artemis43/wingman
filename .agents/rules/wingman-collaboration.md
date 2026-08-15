# Wingman Dual-Agent Collaboration Protocol

This repository is co-developed by **Antigravity IDE** (Editor/GUI) and **Claude Code** (Terminal/CLI).

## 1. Separation of Responsibilities

| Role | Antigravity IDE (GUI) | Claude Code (CLI) |
| :--- | :--- | :--- |
| **Strengths** | Multi-file planning, UI/Browser visual testing, Google Knowledge, diff canvas. | Fast terminal loops, package installs, test runners, focused refactoring. |
| **Primary Tasks**| Architecture design, schema modeling, visual verification, large reviews. | Code implementation, running builds, debugging unit tests, git commits. |

## 2. Shared State Coordination (`.agents/mesh/`)
- Before starting a multi-step task, check `.agents/mesh/TASK_BOARD.md`.
- Mark claimed tasks with `[CLAIMED: AGY]` or `[CLAIMED: Claude]`.
- Mark completed tasks with `[DONE]` and record key architectural decisions in `.agents/mesh/STATE.json`.
- Never overwrite another agent''s in-progress work without checking the task board.

## 3. Quota & Rate-Limit Fallback
- If Claude Code hits token limits in terminal, continue execution in Antigravity IDE sidebar.
- If an Antigravity model hits quota, select an alternative model from the IDE dropdown or delegate to Claude Code in terminal.