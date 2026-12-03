"""Exercise the frozen portable worker without system runtimes or a public relay."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import httpx


async def check_workspace(executable: Path, state: Path, env: dict[str, str], *, windows_enabled: bool) -> None:
    state.mkdir()
    fixture = state / "fixture.txt"
    fixture.write_text("portable-workspace-readback", encoding="utf-8")
    token = secrets.token_urlsafe(32)
    request = {
        "device_id": secrets.token_hex(16),
        "device_name": "Isolated Windows build smoke",
        "gateway_token": token,
        "windows_enabled": windows_enabled,
        "projects": [{"name": "fixture", "root": str(state), "mode": "workspace"}],
    }
    process = await asyncio.create_subprocess_exec(
        str(executable), "--live-bridge-worker",
        cwd=executable.parent,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
        env={**env, "LOCALDEV_MCP_CONFIG_DIR": str(state / "settings")},
    )
    assert process.stdin is not None and process.stdout is not None
    try:
        process.stdin.write(json.dumps(request).encode() + b"\n")
        await process.stdin.drain()
        readiness = json.loads(await asyncio.wait_for(process.stdout.readline(), 65))
        assert isinstance(readiness.get("port"), int), readiness
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{readiness['port']}",
            trust_env=False,
            headers={"Accept": "application/json, text/event-stream"},
        ) as client:
            call = {
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "read", "arguments": {"path": str(fixture)}},
            }
            denied = await client.post("/mcp", json=call)
            assert denied.status_code == 401, denied.status_code
            response = await client.post("/mcp", json=call, headers={"Authorization": f"Bearer {token}"})
            response.raise_for_status()
            assert "portable-workspace-readback" in response.text, response.text[:500]
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 40)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise
    assert process.returncode == 0, process.returncode


async def main(archive: Path, scratch_parent: Path) -> None:
    with TemporaryDirectory(dir=scratch_parent, prefix="smoke-") as directory:
        scratch = Path(directory)
        with ZipFile(archive) as package:
            package.extractall(scratch)
        internal = scratch / "MCP-Live-Agent" / "_internal"
        gui = internal.parent / "MCP-Live.exe"
        assert gui.is_file()
        executable = internal / "MCP-Live-Agent.exe"
        env = {
            name: value for name, value in os.environ.items()
            if name.upper() not in {"CODEXPRO_DIST_DIR", "LOCALDEV_MCP_CONFIG_DIR", "PATH"}
            and not name.upper().startswith(("MCPDEVBRIDGE_", "UV_"))
        }
        system_path = str(Path(os.environ["SYSTEMROOT"]) / "System32")
        env.update(PATH=system_path, TEMP=str(scratch), TMP=str(scratch), PYTHONIOENCODING="utf-8")
        for name in ("node", "uv", "uvx"):
            assert shutil.which(name, path=system_path) is None
            version = subprocess.check_output(
                [str(internal / "runtime" / f"{name}.exe"), "--version"],
                env=env, cwd=scratch, text=True, timeout=10,
            )
            print(f"Bundled {name}: {version.strip()}", flush=True)
        await check_workspace(executable, scratch / "untouched", env, windows_enabled=False)
        print("Frozen workspace: authenticated MCP read and anonymous rejection without system runtimes", flush=True)
        for name in ("uv.exe", "uvx.exe"):
            (internal / "runtime" / name).rename(scratch / name)
        await check_workspace(executable, scratch / "missing-uv", env, windows_enabled=True)
        print("Missing optional Windows runtime: core authenticated MCP read still succeeds", flush=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
