"""
tests/test_wingman_core.py
Unit tests for wingman_core.py
Run: pytest tests/
"""

import json
import os
import sys
import time
import tempfile
import shutil
import pytest

# Bootstrap lib path
_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB  = os.path.join(_HERE, "..", "lib")
sys.path.insert(0, _LIB)

from wingman_core import (
    count_tasks,
    claim_task,
    complete_task,
    check_circuit,
    trip_circuit,
    write_circuit_state,
    read_circuit_state,
    mesh_path,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SAMPLE_BOARD = """\
# Wingman Task Board

> **Protocol**: Claim tasks before starting. Mark tasks complete when finished.

## Active Tasks

| ID | Task Description | Owner | Status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **W-01** | Deploy Caveman Skill | AGY | [DONE] | Done |
| **W-02** | Initialize Mesh | AGY | [DONE] | Done |
| **W-03** | Verify RTK | Claude | [READY] | Pending |
| **W-04** | Smoke Test | Both | [READY] | Pending |
"""


@pytest.fixture
def tmp_project(tmp_path):
    """Create a minimal fake project root with mesh dir."""
    mesh = tmp_path / ".agents" / "mesh"
    mesh.mkdir(parents=True)
    board = mesh / "TASK_BOARD.md"
    board.write_text(SAMPLE_BOARD, encoding="utf-8")
    return str(tmp_path)


# ---------------------------------------------------------------------------
# count_tasks: BUG-02 fix verification
# ---------------------------------------------------------------------------

class TestCountTasks:
    def test_ignores_header_text(self):
        """Header/protocol lines must NOT be counted even if they contain [DONE]."""
        # Old broken board had [DONE] in the header => overcount
        board_with_done_in_header = SAMPLE_BOARD.replace(
            "Mark tasks complete when finished.",
            "Mark `[DONE]` when finished and `[CLAIMED: agent]` when started.",
        )
        counts = count_tasks(board_with_done_in_header)
        assert counts["done"] == 2, "Header [DONE] must not be counted"
        assert counts["claimed"] == 0, "Header [CLAIMED] must not be counted"

    def test_correct_totals(self):
        counts = count_tasks(SAMPLE_BOARD)
        assert counts["total"] == 4
        assert counts["done"] == 2
        assert counts["ready"] == 2
        assert counts["claimed"] == 0

    def test_claimed_counting(self):
        board = SAMPLE_BOARD.replace("[READY] | Pending |\n| **W-04**", "[CLAIMED: Claude] | Working |\n| **W-04**")
        counts = count_tasks(board)
        assert counts["claimed"] == 1
        assert counts["ready"] == 1


# ---------------------------------------------------------------------------
# claim_task: BUG-01 + BUG-05 fix verification
# ---------------------------------------------------------------------------

class TestClaimTask:
    def test_claim_modifies_file(self, tmp_project):
        """BUG-01: claim must actually write to disk."""
        result = claim_task("W-03", "Claude", "Testing", tmp_project)
        assert result["ok"] is True
        board_path = mesh_path("TASK_BOARD.md", tmp_project)
        content = open(board_path, encoding="utf-8").read()
        assert "[CLAIMED: Claude]" in content
        assert "[READY]" not in content.split("W-03")[1].split("\n")[0]

    def test_claim_nonexistent_task(self, tmp_project):
        result = claim_task("W-99", "Claude", "", tmp_project)
        assert result["ok"] is False
        assert "not found" in result["message"]

    def test_claim_already_done_task(self, tmp_project):
        result = claim_task("W-01", "Claude", "", tmp_project)
        assert result["ok"] is False

    def test_claim_idempotent_same_agent(self, tmp_project):
        claim_task("W-03", "Claude", "", tmp_project)
        result2 = claim_task("W-03", "Claude", "", tmp_project)
        assert result2["ok"] is True
        assert "already" in result2["message"]


# ---------------------------------------------------------------------------
# complete_task
# ---------------------------------------------------------------------------

class TestCompleteTask:
    def test_complete_ready_task(self, tmp_project):
        result = complete_task("W-03", "All done", tmp_project)
        assert result["ok"] is True
        content = open(mesh_path("TASK_BOARD.md", tmp_project), encoding="utf-8").read()
        assert "[DONE]" in content

    def test_complete_claimed_task(self, tmp_project):
        claim_task("W-03", "Claude", "", tmp_project)
        result = complete_task("W-03", "Finished", tmp_project)
        assert result["ok"] is True

    def test_complete_nonexistent_task(self, tmp_project):
        result = complete_task("W-99", "", tmp_project)
        assert result["ok"] is False


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------

class TestCircuitBreaker:
    def test_circuit_starts_closed(self, tmp_project):
        tripped, state = check_circuit(tmp_project)
        assert tripped is False
        assert state["is_open"] is False

    def test_trip_persists_to_disk(self, tmp_project):
        trip_circuit("HTTP 429", tmp_project)
        state = read_circuit_state(tmp_project)
        assert state["is_open"] is True
        assert state["consecutive_failures"] == 1

    def test_circuit_resets_after_cooldown(self, tmp_project):
        state = read_circuit_state(tmp_project)
        state["is_open"] = True
        state["trip_time"] = time.time() - 9999  # way past cooldown
        state["cooldown_seconds"] = 60
        write_circuit_state(state, tmp_project)
        tripped, _ = check_circuit(tmp_project)
        assert tripped is False

    def test_circuit_stays_open_during_cooldown(self, tmp_project):
        trip_circuit("HTTP 429", tmp_project)
        tripped, _ = check_circuit(tmp_project)
        assert tripped is True