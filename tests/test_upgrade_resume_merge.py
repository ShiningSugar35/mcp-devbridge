"""Regression cases for the unified branch's upgrade handoff."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from local_dev_mcp_bridge import desktop_main as dm


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("modern_with_stale_selection", ["running"]),
        ("modern_with_removed_selection", ["running"]),
        ("modern_empty", []),
        ("legacy_only", ["selected"]),
        ("invalid_list", []),
        ("invalid_object", []),
    ],
)
def test_upgrade_snapshot_controls_restore_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, expected: list[str]
) -> None:
    """A modern snapshot must not restore an unrelated legacy selection."""
    running = tmp_path / "running"
    selected = tmp_path / "selected"
    running.mkdir()
    selected.mkdir()
    projects = {
        str(running): SimpleNamespace(id="running", root_path=str(running), permission_mode="workspace"),
        str(selected): SimpleNamespace(id="selected", root_path=str(selected), permission_mode="workspace"),
    }
    payloads: dict[str, Any] = {
        "modern_with_stale_selection": {
            "project_roots": [str(running)],
            "project_root": str(selected),
        },
        "modern_with_removed_selection": {
            "project_roots": [str(running)],
            "project_root": str(tmp_path / "removed"),
        },
        "modern_empty": {"project_roots": [], "project_root": str(selected)},
        "legacy_only": {"project_root": str(selected)},
        "invalid_list": {"project_roots": "invalid", "project_root": str(selected)},
        "invalid_object": ["invalid"],
    }
    monkeypatch.setattr(dm.constants, "config_dir", lambda: tmp_path)
    restored: list[str] = []
    selections: list[str] = []
    logs: list[str] = []
    window = SimpleNamespace(
        pm=SimpleNamespace(by_root=projects.get),
        _app_config=SimpleNamespace(
            first_system_risk_accepted=False, full_system_risk_accepted=False
        ),
        _append_log=logs.append,
        _select_root=selections.append,
        _apply_selected_project=lambda: None,
        _start_upgrade_resume_targets=lambda targets: restored.extend(p.id for p in targets),
    )
    request = tmp_path / "upgrade-resume.json"
    request.write_text(json.dumps(payloads[mode]), encoding="utf-8")

    dm.MainWindow._resume_upgrade_if_requested(window)  # type: ignore[arg-type]

    assert restored == expected
    assert not request.exists()
    assert selections == ([projects[str(running if expected[0] == "running" else selected)].root_path] if expected else [])
