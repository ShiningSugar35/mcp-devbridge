import hashlib

from starlette.testclient import TestClient

from local_dev_mcp_bridge.live_server import create_app


def test_windows_and_linux_downloads_keep_separate_immutable_urls(tmp_path, monkeypatch):
    windows = tmp_path / "windows.zip"
    windows.write_bytes(b"windows portable archive")
    linux = tmp_path / "linux.tar.gz"
    linux.write_bytes(b"linux portable archive")
    monkeypatch.setenv("MCP_LIVE_LINUX_DOWNLOAD_FILE", str(linux))
    with TestClient(create_app("o" * 32, "a" * 32, download_file=windows)) as client:
        page = client.get("/download")
        assert "Windows x64" in page.text and "Linux x86-64" in page.text
        for platform, archive, suffix, mime in (
            ("windows", windows, ".zip", "application/zip"),
            ("linux", linux, ".tar.gz", "application/gzip"),
        ):
            data = archive.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            expected = f"/download/artifacts/{digest}{suffix}"
            latest = client.get(f"/download/{platform}", follow_redirects=False)
            assert latest.status_code == 307
            assert latest.headers["location"] == expected
            assert latest.headers["cache-control"] == "no-store"
            assert expected in page.text
            full = client.get(expected)
            assert full.content == data
            assert full.headers["content-type"] == mime
            assert archive.name in full.headers["content-disposition"]
            assert full.headers["etag"] == f'"{digest}"'
            chunk = client.get(expected, headers={"Range": "bytes=0-4"})
            assert chunk.status_code == 206 and chunk.content == data[:5]
        assert client.get("/download/artifacts/" + "0" * 64 + ".tar.gz").status_code == 404
        assert client.get("/mcp").status_code == 401
