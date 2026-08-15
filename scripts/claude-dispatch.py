#!/usr/bin/env python3
"""
Claude Dispatcher v2.0 (Layer 3: Reverse Delegation)
Fixes: BUG-03 (BOM), shell=True removed, structured JSON output.

Usage:
  python scripts/claude-dispatch.py --prompt "Refactor auth helper" --task-id W-04
  python scripts/claude-dispatch.py --prompt "..." --task-id W-04 --json
"""

import sys
import os
import subprocess
import argparse
import json
import time

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Resolve project root / core
_CLI_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_CLI_DIR, ".."))
_LIB_PATH = os.path.join(_REPO_ROOT, "lib")
if _LIB_PATH not in sys.path:
    sys.path.insert(0, _LIB_PATH)

try:
    from wingman_core import find_project_root, claim_task, complete_task
    PROJECT_ROOT = find_project_root()
    _CORE_OK = True
except ImportError:
    PROJECT_ROOT = _REPO_ROOT
    _CORE_OK = False


def main():
    parser = argparse.ArgumentParser(description="Headless Claude Dispatcher")
    parser.add_argument("--prompt", required=True, help="Task prompt for Claude Code")
    parser.add_argument("--task-id", help="Task ID to update in TASK_BOARD.md")
    parser.add_argument("--timeout", type=int, default=180, help="Timeout in seconds (default 180)")
    parser.add_argument("--json", dest="json_out", action="store_true",
                        help="Emit structured JSON output instead of plain text")
    args = parser.parse_args()

    start_time = time.time()

    if not args.json_out:
        print("[Wingman Dispatch] Sending task to Claude Code...")

    # Claim task before dispatching
    claim_result = None
    if args.task_id and _CORE_OK:
        claim_result = claim_task(args.task_id, "Claude", "Dispatched from IDE", PROJECT_ROOT)
        if not args.json_out:
            icon = "[OK]" if claim_result["ok"] else "[WARN]"
            print("{} {}".format(icon, claim_result["message"]))

    stdout_text = ""
    stderr_text = ""
    returncode = -1
    error_msg = None

    try:
        # No shell=True - use list form
        cmd = ["claude", "-p", args.prompt]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=args.timeout,
            shell=False,
        )
        stdout_text = res.stdout
        stderr_text = res.stderr
        returncode = res.returncode

        if not args.json_out:
            print("\n--- CLAUDE OUTPUT ---")
            print(stdout_text)
            if stderr_text:
                print("\n--- CLAUDE STDERR ---")
                print(stderr_text)

    except FileNotFoundError:
        error_msg = "'claude' CLI not found in PATH. Install Claude Code: https://claude.ai/download"
        if not args.json_out:
            print("[Error] {}".format(error_msg))
        returncode = 127
    except subprocess.TimeoutExpired:
        error_msg = "Task timed out after {}s.".format(args.timeout)
        if not args.json_out:
            print("[Error] {}".format(error_msg))
        returncode = 124
    except Exception as e:
        error_msg = str(e)
        if not args.json_out:
            print("[Error] {}".format(error_msg))
        returncode = 1

    # Complete task if successful
    complete_result = None
    if args.task_id and returncode == 0 and _CORE_OK:
        complete_result = complete_task(args.task_id, "Completed via headless dispatch", PROJECT_ROOT)
        if not args.json_out:
            icon = "[OK]" if complete_result["ok"] else "[WARN]"
            print("{} {}".format(icon, complete_result["message"]))

    elapsed = time.time() - start_time

    # Structured JSON output for IDE consumption
    if args.json_out:
        output = {
            "task_id": args.task_id,
            "returncode": returncode,
            "elapsed_seconds": round(elapsed, 2),
            "stdout": stdout_text,
            "stderr": stderr_text,
            "error": error_msg,
            "claim": claim_result,
            "complete": complete_result,
        }
        print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()