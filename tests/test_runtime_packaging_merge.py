"""Selected production-runtime packaging behavior from the branch integration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import prepare_codexpro_runtime as runtime


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    source = tmp_path / "source"
    target = tmp_path / "build" / "codexpro-runtime"
    source.mkdir()
    (source / "dist").mkdir()
    (source / "dist" / "main.js").write_text("new runtime", encoding="utf-8")
    (source / "package.json").write_text("{}", encoding="utf-8")
    (source / "package-lock.json").write_text(
        json.dumps({
            "lockfileVersion": 3,
            "packages": {
                "": {},
                "node_modules/prod": {},
                "node_modules/dev": {"dev": True},
            },
        }),
        encoding="utf-8",
    )
    for name in ("prod", "dev"):
        dep = source / "node_modules" / name
        dep.mkdir(parents=True)
        (dep / "index.js").write_text(name, encoding="utf-8")
    target.mkdir(parents=True)
    (target / "previous.txt").write_text("last successful runtime", encoding="utf-8")
    monkeypatch.setattr(runtime, "SOURCE", source)
    monkeypatch.setattr(runtime, "TARGET", target)
    return source, target


def test_production_runtime_replaces_only_generated_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = _fixture(tmp_path, monkeypatch)
    assert runtime.main() == 0
    assert (target / "dist" / "main.js").read_text(encoding="utf-8") == "new runtime"
    assert (target / "node_modules" / "prod" / "index.js").is_file()
    assert not (target / "node_modules" / "dev").exists()
    assert not (target / "previous.txt").exists()
    assert (source / "node_modules" / "dev" / "index.js").is_file()


def test_failed_preparation_keeps_last_successful_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = _fixture(tmp_path, monkeypatch)
    (source / "node_modules" / "prod" / "index.js").unlink()
    (source / "node_modules" / "prod").rmdir()
    with pytest.raises(RuntimeError, match="Production dependency missing"):
        runtime.main()
    assert (target / "previous.txt").read_text(encoding="utf-8") == "last successful runtime"
    assert not (target / "dist").exists()
    assert sorted(p.name for p in target.parent.iterdir()) == ["codexpro-runtime"]


def test_publish_failure_restores_previous_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _source, target = _fixture(tmp_path, monkeypatch)
    rename = Path.rename

    def fail_publish(path: Path, destination: Path) -> Path:
        if path.name == "candidate" and destination == target:
            raise OSError("simulated replacement failure")
        return rename(path, destination)

    monkeypatch.setattr(Path, "rename", fail_publish)
    with pytest.raises(OSError, match="simulated replacement failure"):
        runtime.main()
    assert (target / "previous.txt").read_text(encoding="utf-8") == "last successful runtime"
    assert sorted(p.name for p in target.parent.iterdir()) == ["codexpro-runtime"]


def test_failed_restore_retains_recovery_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _source, target = _fixture(tmp_path, monkeypatch)
    rename = Path.rename

    def fail_replacement(path: Path, destination: Path) -> Path:
        if destination == target:
            raise OSError("simulated destination failure")
        return rename(path, destination)

    monkeypatch.setattr(Path, "rename", fail_replacement)
    with pytest.raises(RuntimeError, match="previous generated runtime retained"):
        runtime.main()
    previous = list(target.parent.glob(".codexpro-runtime-*/previous/previous.txt"))
    assert len(previous) == 1
    assert previous[0].read_text(encoding="utf-8") == "last successful runtime"
