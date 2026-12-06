"""Optional Windows bridge: reuse the fixed-version uv cache on restart."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from local_dev_mcp_bridge import engines

_MISS = (
    "No solution found when resolving tool dependencies:\n"
    "Packages were unavailable because the network was disabled.\n"
)


class _FakeProcess:
    def __init__(self, command: list[str], env: dict[str, str], masked: tuple[str, ...],
                 outcome: str) -> None:
        self.cmd = command
        self.env = env
        self.secrets = masked
        self.is_running = outcome == "ready"
        self.returncode = None if self.is_running else 1
        self.log = engines.ProcessLog()
        self.log.append(_MISS if outcome == "miss" else "application startup failed")
        self.pid = 42
        self.events: list[str] = []

    def record_event(self, message: str) -> None:
        self.events.append(message)

    def drain_output(self, timeout_seconds: float) -> None:
        assert timeout_seconds >= 0

    def stop(self, timeout_seconds: float = 8.0, *, terminate_descendants: bool = False) -> None:
        self.is_running = False


@pytest.mark.parametrize(
    ("outcomes", "foreign_listener", "configured_offline", "inherited", "expected_ready", "expected_launches"),
    [
        (["ready"], False, None, False, True, 1),
        (["miss", "ready"], False, None, False, True, 2),
        (["crash"], False, None, False, False, 1),
        (["miss", "crash"], False, None, False, False, 2),
        (["miss"], True, None, False, False, 1),
        (["miss"], False, "1", False, False, 1),
        (["miss"], False, "1", True, False, 1),
        (["ready"], False, "0", False, True, 1),
    ],
)
def test_windows_bridge_cache_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    outcomes: list[str], foreign_listener: bool, configured_offline: str | None,
    inherited: bool, expected_ready: bool, expected_launches: int,
) -> None:
    manager = engines.WindowsBridgeManager(uvx_exe="uvx", log_dir=tmp_path, port=28739)
    spawned: list[_FakeProcess] = []

    def spawn(command: list[str], env: dict[str, str], masked: tuple[str, ...],
              log_file: Path) -> Any:
        assert log_file == tmp_path / "windows_mcp.log"
        proc = _FakeProcess(command, env, masked, outcomes[len(spawned)])
        spawned.append(proc)
        manager._proc = proc  # type: ignore[assignment]
        return proc

    def listening(_port: int) -> bool:
        return bool(spawned and (foreign_listener or spawned[-1].is_running))

    monkeypatch.setattr(manager, "_spawn", spawn)
    monkeypatch.setattr(engines, "port_listening", listening)
    monkeypatch.delenv("UV_OFFLINE", raising=False)
    extra: dict[str, str] = {}
    if configured_offline is not None:
        if inherited:
            monkeypatch.setenv("UV_OFFLINE", configured_offline)
        else:
            extra["UV_OFFLINE"] = configured_offline
    manager.start("t" * 32, extra_env=extra)
    assert manager.wait_ready(timeout_seconds=0.5) is expected_ready
    assert len(spawned) == expected_launches
    assert spawned[0].env.get("UV_OFFLINE") == (None if inherited else configured_offline or "1")
    assert spawned[0].cmd[1:4] == [
        "--from", f"windows-mcp=={engines.WINDOWS_MCP_PINNED_VERSION}", "windows-mcp",
    ]
    if expected_launches == 2:
        assert spawned[1].cmd == spawned[0].cmd
        assert spawned[1].env == {k: v for k, v in spawned[0].env.items() if k != "UV_OFFLINE"}
        assert spawned[1].secrets == spawned[0].secrets
    assert manager.state == (engines.EngineState.READY if expected_ready else engines.EngineState.ERROR)
