# CLAUDE.md — Wingman Protocol

## System Rules & Token Efficiency
You are operating inside the **Wingman** co-development workspace alongside **Antigravity IDE**.

### 1. Token Minimization (Strict)
- **Caveman Communication**: Be terse and direct. Strip pleasantries, filler words, and conversational fluff. Keep code, file paths, line numbers, and errors exact.
- **Shell Commands**: Always run shell commands with the `rtk` prefix when available (e.g. `rtk git status`, `rtk git diff --stat`, `rtk npm test`).
- **Targeted Edits**: Edit only specific lines/chunks. Never reprint entire unchanged files.

### 2. Dual-Agent Coordination
- Check `.agents/mesh/TASK_BOARD.md` before claiming or modifying tasks.
- Mark your claimed tasks as `[CLAIMED: Claude]`.
- Update `.agents/mesh/TASK_BOARD.md` to `[DONE]` upon completion.
- Check `.agents/mesh/STATE.json` for current project state and milestones.

### 3. Architecture & Build Commands
- Diagnostic health check: `powershell -File scripts/wingman-doctor.ps1`
- RTK analytics: `rtk gain`