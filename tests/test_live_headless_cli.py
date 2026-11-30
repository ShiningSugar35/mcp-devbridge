"""Verify the public headless entry point selects the expected permissions."""
from io import StringIO
from pathlib import Path

import pytest

from local_dev_mcp_bridge import live_agent


@pytest.mark.parametrize("mode", [None, "workspace"])
def test_headless_cli_shares_only_the_explicit_workspace(monkeypatch, tmp_path, mode):
    calls = []

    async def record(endpoint, credential, name, workspace, **options):
        calls.append((endpoint, credential, name, workspace, options.get("bridge_permissions")))

    monkeypatch.setattr(live_agent, "serve_agent", record)
    monkeypatch.setattr(live_agent.sys, "stdin", StringIO("test-credential-from-stdin\n"))
    args = ["https://example.test", str(tmp_path), "--name", "headless-test"]
    if mode:
        args.extend(("--mode", mode))

    assert live_agent.main(args) == 0
    expected = (
        ({"workspace": tmp_path}, {"workspace": "workspace"}) if mode else (Path(tmp_path), None)
    )
    assert calls == [
        ("https://example.test", "test-credential-from-stdin", "headless-test", *expected)
    ]
