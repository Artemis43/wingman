# Token Efficiency & RTK Execution Rules

To maximize system throughput and protect API quotas across both Antigravity and Claude Code:

## 1. Shell Output Minimization (RTK)
- All shell, terminal, and diagnostic commands MUST be run with `rtk` prefix when available (e.g. `rtk git status`, `rtk git diff --stat`, `rtk npm test`, `rtk cargo test`, `rtk grep`).
- Do not dump multi-megabyte log files into conversation context. Quote only the exact failing assertion line or stack trace snippet.

## 2. AST-Targeted File Operations
- Use slice-based viewing (exact line ranges `StartLine`/`EndLine`) rather than loading entire 1,000+ line files.
- When proposing edits, replace only specific contiguous chunks rather than rewriting entire files.

## 3. Communication Density (Caveman Standard)
- Default to terse, high-signal responses. Strip conversational fluff, preamble, and pleasantries.
- Retain exact code blocks, compiler errors, file links, and line numbers verbatim.
- Avoid repetitive re-summarizing of unchanged artifacts or previous turns.

## 4. Prompt Cache Protection (Prefix Anchoring)
- Keep system instructions, style guides, and tool schemas as a static byte-zero prefix.
- Never inject dynamic timestamps or unstable headers at the top of instructions.