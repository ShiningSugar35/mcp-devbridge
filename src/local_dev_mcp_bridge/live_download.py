"""Public downloads for the explicitly configured portable clients."""

from __future__ import annotations

import hashlib
import html
import os
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.routing import Route


def _install_archive(
    app: Starlette, path: Path, *, platform: str, label: str, suffix: str, media_type: str
) -> str:
    archive = path.resolve(strict=True)
    if not archive.is_file() or not archive.name.lower().endswith(suffix):
        raise ValueError(f"MCP Live {label} 下载文件必须为 {suffix}。")
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    asset_url = f"/download/artifacts/{digest}{suffix}"

    async def latest_archive(_: Request) -> RedirectResponse:
        return RedirectResponse(asset_url, headers={"Cache-Control": "no-store"})

    async def download_archive(_: Request) -> FileResponse:
        return FileResponse(
            archive, filename=archive.name, media_type=media_type,
            headers={"Cache-Control": "public, max-age=31536000, immutable", "ETag": f'"{digest}"'},
        )

    app.routes.extend([
        Route(f"/download/{platform}", latest_archive, methods=["GET"]),
        Route(asset_url, download_archive, methods=["GET"]),
    ])
    size_mb = archive.stat().st_size / 1_000_000
    return f"""<section>
<p>{label} · {size_mb:.1f} MB</p>
<a href="{asset_url}">下载 {label}</a>
<small>{html.escape(archive.name)}</small>
<small>SHA-256</small>
<code>{digest}</code>
</section>"""


def install_download(app: Starlette, path: Path) -> None:
    cards = [_install_archive(
        app, path, platform="windows", label="Windows x64 便携端",
        suffix=".zip", media_type="application/zip",
    )]
    linux_path = os.environ.get("MCP_LIVE_LINUX_DOWNLOAD_FILE", "")
    if linux_path:
        cards.append(_install_archive(
            app, Path(linux_path), platform="linux", label="Linux x86-64 命令行客户端",
            suffix=".tar.gz", media_type="application/gzip",
        ))
    page = f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MCP Live 下载</title>
<style>
body {{font: 16px/1.6 system-ui,sans-serif; margin: 0; color:#18283b; background:#f4f7fb}}
main {{width:min(36rem, calc(100% - 3rem)); margin:8vh auto; background:white;
  box-sizing:border-box; padding:clamp(18px,5vw,36px); border:1px solid #dae3ed; border-radius:12px}}
h1 {{margin:0; font-size:2rem}} p {{margin:12px 0 16px}}
section + section {{margin-top:24px; padding-top:12px; border-top:1px solid #dae3ed}}
a {{display:inline-block; padding:9px 17px; color:white; background:#245bd7; border-radius:7px}}
code {{display:block; font-size:0.82rem; overflow-wrap:anywhere}}
small {{display:block; margin-top:12px; color:#52627a}}
</style>
<main>
<h1>MCP Live</h1>
{"".join(cards)}
</main>
</html>"""

    async def download_page(_: Request) -> HTMLResponse:
        return HTMLResponse(
            page,
            headers={
                "Cache-Control": "no-cache",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
            },
        )

    app.routes.append(Route("/download", download_page, methods=["GET"]))
