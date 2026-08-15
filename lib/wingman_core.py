#!/usr/bin/env python3
"""
wingman_core.py -- Shared logic for Wingman MCP Server and CLI.

Provides:
  - File-locked TASK_BOARD.md read/write (safe for concurrent agents)
  - claim_task() / complete_task()
  - count_tasks() with regex that only matches table data rows
  - Persistent circuit breaker state in .agents/mesh/circuit_state.json
  - Project root discovery
"""

import json
import os
import re
import sys
import time

# ---------------------------------------------------------------------------
# Platform-safe file locking
# ---------------------------------------------------------------------------
if sys.platform == "win32":
    import msvcrt

    def _lock_file(fh):
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            pass  # Best-effort on Windows

    def _unlock_file(fh):
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
else:
    import fcntl

    def _lock_file(fh):
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)

    def _unlock_file(fh):
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


# ---------------------------------------------------------------------------
# Project root discovery
# ---------------------------------------------------------------------------
def find_project_root(start=None):
    """Walk upward to find nearest .agents/mesh dir or CLAUDE.md.
    Falls back to WINGMAN_PROJECT_ROOT env var, then cwd."""
    env_root = os.environ.get("WINGMAN_PROJECT_ROOT")
    if env_root and os.path.isdir(env_root):
        return env_root

    candidate = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isdir(os.path.join(candidate, ".agents", "mesh")):
            return candidate
        if os.path.isfile(os.path.join(candidate, "CLAUDE.md")):
            return candidate
        parent = os.path.dirname(candidate)
        if parent == candidate:
            break
        candidate = parent
    return os.getcwd()


def mesh_path(filename, root=None):
    """Return absolute path to a file inside .agents/mesh/."""
    r = root or find_project_root()
    return os.path.join(r, ".agents", "mesh", filename)


# ---------------------------------------------------------------------------
# Task Board I/O (file-locked)
# ---------------------------------------------------------------------------
def read_task_board(root=None):
    path = mesh_path("TASK_BOARD.md", root)
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return f.read()


# ---------------------------------------------------------------------------
# Task operations  (BUG-01, BUG-05 fixes)
# ---------------------------------------------------------------------------
def claim_task(task_id, agent_name, notes="", root=None):
    """Atomically claim a [READY] task. Returns {"ok": bool, "message": str}."""
    path = mesh_path("TASK_BOARD.md", root)
    if not os.path.exists(path):
        return {"ok": False, "message": "TASK_BOARD.md not found at {}".format(path)}

    target = "**{}**".format(task_id)
    found = False
    already_claimed = False

    with open(path, "r+", encoding="utf-8-sig", errors="replace") as fh:
        try:
            _lock_file(fh)
            content = fh.read()
            lines = content.splitlines(keepends=True)
            new_lines = []
            for line in lines:
                if target in line and re.match(r"^\s*\|", line):
                    if "[READY]" in line:
                        line = line.replace("[READY]", "[CLAIMED: {}]".format(agent_name), 1)
                        if notes:
                            line = line.rstrip("\r\n") + " ({})\n".format(notes)
                        found = True
                    elif "[CLAIMED: {}]".format(agent_name) in line:
                        already_claimed = True
                new_lines.append(line)
            fh.seek(0)
            fh.write("".join(new_lines))
            fh.truncate()
        finally:
            _unlock_file(fh)

    if already_claimed:
        return {"ok": True, "message": "Task {} already claimed by {}.".format(task_id, agent_name)}
    if found:
        _append_activity_log(task_id, "CLAIMED", "by {}. {}".format(agent_name, notes), root)
        _update_state_on_change(root)
        return {"ok": True, "message": "Task {} claimed by {}.".format(task_id, agent_name)}
    return {"ok": False, "message": "Task {} not found or not in [READY] state.".format(task_id)}


def complete_task(task_id, summary="", root=None):
    """Atomically mark a task [DONE]. Returns {"ok": bool, "message": str}."""
    path = mesh_path("TASK_BOARD.md", root)
    if not os.path.exists(path):
        return {"ok": False, "message": "TASK_BOARD.md not found at {}".format(path)}

    target = "**{}**".format(task_id)
    found = False

    with open(path, "r+", encoding="utf-8-sig", errors="replace") as fh:
        try:
            _lock_file(fh)
            content = fh.read()
            lines = content.splitlines(keepends=True)
            new_lines = []
            for line in lines:
                if target in line and re.match(r"^\s*\|", line):
                    if "[DONE]" in line:
                        found = True  # already done
                    elif re.search(r"\[CLAIMED:[^\]]+\]|\[READY\]", line):
                        line = re.sub(r"\[CLAIMED:[^\]]+\]", "[DONE]", line)
                        line = line.replace("[READY]", "[DONE]")
                        if summary:
                            line = line.rstrip("\r\n") + " -- {}\n".format(summary)
                        found = True
                new_lines.append(line)
            fh.seek(0)
            fh.write("".join(new_lines))
            fh.truncate()
        finally:
            _unlock_file(fh)

    if found:
        _append_activity_log(task_id, "DONE", summary, root)
        _update_state_on_change(root)
        return {"ok": True, "message": "Task {} marked [DONE].".format(task_id)}
    return {"ok": False, "message": "Task {} not found in TASK_BOARD.md.".format(task_id)}


# ---------------------------------------------------------------------------
# Safe task counting  (BUG-02 fix: only match table data rows)
# ---------------------------------------------------------------------------
_TABLE_ROW_RE = re.compile(r"^\s*\|\s*\*\*W-\d+\*\*")


def count_tasks(content):
    """Count tasks by status. Only inspects table data rows (| **W-xx** ...)."""
    total = done = claimed = ready = 0
    for line in content.splitlines():
        if _TABLE_ROW_RE.match(line):
            total += 1
            if "[DONE]" in line:
                done += 1
            elif re.search(r"\[CLAIMED:[^\]]+\]", line):
                claimed += 1
            elif "[READY]" in line:
                ready += 1
    return {"total": total, "done": done, "claimed": claimed, "ready": ready}


# ---------------------------------------------------------------------------
# Activity log  (Feature: Agent Activity Log)
# ---------------------------------------------------------------------------
def _append_activity_log(task_id, status, notes, root=None):
    log_path = mesh_path("ACTIVITY_LOG.md", root)
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    entry = "| {} | {} | {} | {} |\n".format(timestamp, task_id, status, notes or "-")
    if not os.path.exists(log_path):
        header = "# Wingman Activity Log\n\n| Timestamp | Task | Status | Notes |\n|---|---|---|---|\n"
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(header + entry)
    else:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(entry)


# ---------------------------------------------------------------------------
# Persistent circuit breaker  (CQ-03 fix)
# ---------------------------------------------------------------------------
_CIRCUIT_DEFAULTS = {
    "is_open": False,
    "trip_time": 0,
    "cooldown_seconds": 60,
    "consecutive_failures": 0,
    "max_failures": 3,
}


def read_circuit_state(root=None):
    path = mesh_path("circuit_state.json", root)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return {**_CIRCUIT_DEFAULTS, **json.load(f)}
        except Exception:
            pass
    return dict(_CIRCUIT_DEFAULTS)


def write_circuit_state(state, root=None):
    path = mesh_path("circuit_state.json", root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def check_circuit(root=None):
    """Returns (is_tripped: bool, state: dict)."""
    state = read_circuit_state(root)
    if not state["is_open"]:
        return False, state
    if time.time() - state["trip_time"] > state["cooldown_seconds"]:
        state["is_open"] = False
        state["consecutive_failures"] = 0
        write_circuit_state(state, root)
        return False, state
    return True, state


def trip_circuit(reason, root=None):
    state = read_circuit_state(root)
    state["is_open"] = True
    state["trip_time"] = time.time()
    state["consecutive_failures"] = state.get("consecutive_failures", 0) + 1
    write_circuit_state(state, root)
    return state


# ---------------------------------------------------------------------------
# STATE.json auto-update  (DI-01 fix)
# ---------------------------------------------------------------------------
def _update_state_on_change(root=None):
    """Refresh task_counts + last_updated in STATE.json."""
    path = mesh_path("STATE.json", root)
    try:
        state = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                state = json.load(f)
        state["last_updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        board = read_task_board(root)
        state["task_counts"] = count_tasks(board)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass  # Non-fatal