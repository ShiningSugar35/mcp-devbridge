"""Cross-platform descendant ownership regression adapted from master 0675430."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psutil

from local_dev_mcp_bridge.shell import run_program


def test_timeout_reaps_owned_descendant(tmp_path: Path) -> None:
    # Use a private PID receipt, not a scan of unrelated ping/sleep processes.
    receipt = tmp_path / "child.pid"
    parent_code = (
        "import pathlib,subprocess,sys,time; "
        "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        "pathlib.Path(sys.argv[1]).write_text(str(child.pid),encoding='utf-8'); "
        "time.sleep(60)"
    )
    result = run_program(
        sys.executable,
        ["-c", parent_code, str(receipt)],
        cwd=tmp_path,
        timeout_seconds=4,
    )
    assert result.timed_out
    assert receipt.is_file(), "fixture must create a real child before timeout"
    child_pid = int(receipt.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and psutil.pid_exists(child_pid):
        try:
            child = psutil.Process(child_pid)
            if child.status() == psutil.STATUS_ZOMBIE:
                return  # POSIX reparented zombie is no longer executing.
        except psutil.NoSuchProcess:
            return
        time.sleep(0.05)
    assert not psutil.pid_exists(child_pid), (
        f"owned child {child_pid} survived timeout on {os.name}"
    )
