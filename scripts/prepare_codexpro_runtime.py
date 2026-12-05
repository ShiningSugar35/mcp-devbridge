from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "third_party" / "codexpro"
TARGET = ROOT / "build" / "codexpro-runtime"


def _copy_package(source: Path, target: Path) -> None:
    shutil.copytree(
        source,
        target,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("node_modules", ".bin"),
    )


def _prepare_candidate(candidate: Path, packages: dict) -> tuple[int, int, int]:
    candidate.mkdir()
    for name in ("package.json", "package-lock.json"):
        shutil.copy2(SOURCE / name, candidate / name)
    shutil.copytree(SOURCE / "dist", candidate / "dist")

    copied = 0
    skipped_dev = 0
    for relative, metadata in sorted(packages.items(), key=lambda item: item[0].count("/")):
        if not relative.startswith("node_modules/"):
            continue
        if not isinstance(metadata, dict):
            continue
        if bool(metadata.get("dev")):
            skipped_dev += 1
            continue
        source = SOURCE / Path(relative)
        if not source.is_dir():
            raise RuntimeError(f"Production dependency missing from source tree: {relative}")
        target = candidate / Path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        _copy_package(source, target)
        copied += 1

    total_bytes = sum(path.stat().st_size for path in candidate.rglob("*") if path.is_file())
    return copied, skipped_dev, total_bytes


def main() -> int:
    lock_path = SOURCE / "package-lock.json"
    payload = json.loads(lock_path.read_text(encoding="utf-8"))
    packages = payload.get("packages")
    if payload.get("lockfileVersion") != 3 or not isinstance(packages, dict):
        raise RuntimeError("CodexPro package-lock.json must use lockfileVersion 3.")

    # Build on the same volume as the destination. An incomplete copy must
    # never replace the last usable generated runtime.
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".codexpro-runtime-", dir=TARGET.parent))
    candidate = staging / "candidate"
    previous = staging / "previous"
    preserve_recovery = False
    try:
        copied, skipped_dev, total_bytes = _prepare_candidate(candidate, packages)
        try:
            if TARGET.exists():
                TARGET.rename(previous)
            candidate.rename(TARGET)
        except BaseException:
            if previous.exists():
                # Keep recovery data even if restoring it is interrupted.
                preserve_recovery = True
                try:
                    previous.rename(TARGET)
                except OSError as recovery_error:
                    raise RuntimeError(
                        f"Runtime replacement failed; previous generated runtime retained at {previous}"
                    ) from recovery_error
                preserve_recovery = False
            raise
    finally:
        if not preserve_recovery:
            shutil.rmtree(staging)

    print(f"CodexPro production runtime: {copied} packages, {skipped_dev} dev packages skipped")
    print(f"CodexPro production runtime size: {total_bytes / 1024 / 1024:.2f} MiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
