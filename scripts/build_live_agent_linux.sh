#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$root"
if [[ "$(uname -sm)" != "Linux x86_64" ]]; then
    echo "Build this client on Linux x86-64." >&2
    exit 2
fi
node="$(command -v node)"
if [[ "$("$node" --version)" != v22.19.0 ]]; then
    echo "Node.js v22.19.0 is required to build the bundled CodexPro engine." >&2
    exit 2
fi

mkdir -p -- "$root/build" "$root/dist"
stage="$(mktemp -d "$root/build/mcp-live-linux.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
export TMPDIR="$stage" UV_CACHE_DIR="$stage/uv-cache" npm_config_cache="$stage/npm-cache"
export UV_PYTHON_INSTALL_DIR="$stage/managed-python" PYTHONDONTWRITEBYTECODE=1
uv python install 3.12 --no-bin
python="$(uv python find --managed-python 3.12)"
python_root="$(dirname -- "$(dirname -- "$(realpath "$python")")")"
[[ "$python_root" == "$UV_PYTHON_INSTALL_DIR/"* ]]

(
    cd third_party/codexpro
    npm ci
    npm run build
)
"$python" scripts/prepare_codexpro_runtime.py

name=MCP-Live-Linux-x64
bundle="$stage/$name"
mkdir -p -- "$bundle/build" "$bundle/runtime" "$bundle/src"
cp -a -- "$python_root" "$bundle/runtime/cpython"
cp -R -- src/local_dev_mcp_bridge "$bundle/src/"
cp -R -- build/codexpro-runtime "$bundle/build/"
find "$bundle/src" -type d -name __pycache__ -prune -exec rm -r -- {} +
install -m 0755 -- packaging/live-client/mcp-live "$bundle/mcp-live"
install -m 0755 -- "$node" "$bundle/runtime/node"
install -m 0755 -- "$(command -v uv)" "$(command -v uvx)" "$bundle/runtime/"
install -m 0644 -- LICENSE THIRD_PARTY_LICENSES.md docs/MCP_LIVE_DEPLOYMENT_ZH.md "$bundle/"
uv pip install --python "$bundle/runtime/cpython/bin/python3.12" --target "$bundle/runtime/python" \
    --only-binary :all: --no-deps -r packaging/live-server/requirements.txt
"$bundle/mcp-live" --help >/dev/null
tar -C "$stage" -czf "$stage/$name.tar.gz" "$name"
mv -- "$stage/$name.tar.gz" "$root/dist/$name.tar.gz"
sha256sum "$root/dist/$name.tar.gz"
