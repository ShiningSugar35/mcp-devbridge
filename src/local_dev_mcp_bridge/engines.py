"""CodexPro / Windows-MCP engine subprocess lifecycle (no UI, no Qt).

Pure-Python module so the state machine, command building, readiness parsing,
and secret handling are unit-testable without a display server.

Two engines are managed:

* ``CodexProManager`` - the default project engine. Runs
  ``third_party/codexpro``'s ``dist/http.js`` on a FIXED internal port
  (``CODEXPRO_LOCAL_PORT``) bound to 127.0.0.1.
* ``WindowsBridgeManager`` (optional) - the uvx-run Windows-MCP bridge on
  another FIXED internal port (``WINDOWS_BRIDGE_PORT``). It only listens on
  loopback; the app never passes its URL to CodexPro (the fork's
  ``windowsBridge.ts`` uses the fixed default port or its own env).

Secrets (codexpro HTTP token, windows bridge bearer) are never written to
logs: every captured line passes through :func:`redact_line` which masks the
exact secret values, and ``--auth-key`` style values are hidden in command
logs.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from . import constants
from .platform_support import IS_WINDOWS, popen_platform_kwargs, runtime_filename

# 端口默认值集中维护（constants.DEFAULT_*_PORT）；下列为引擎层兼容别名。
CODEXPRO_LOCAL_PORT = constants.DEFAULT_CODEXPRO_PORT
WINDOWS_BRIDGE_PORT = constants.DEFAULT_WINDOWS_MCP_PORT
# 锁定 Windows-MCP 发布版本：上游迭代频繁（0.8.5 起 requires-python >=3.14），
# 白名单/协议均按锁定版本验证。升级必须通过兼容性测试后人工修改此常量。
WINDOWS_MCP_PINNED_VERSION = "0.8.2"
BUNDLED_NODE_VERSION = "22.19.0"
BUNDLED_UV_VERSION = "0.11.25"
DEFAULT_ENGINE_START_TIMEOUT_SECONDS = 90
DEFAULT_WINDOWS_START_TIMEOUT_SECONDS = 240  # first uvx run may fetch the package
READY_POLL_INTERVAL_SECONDS = 0.15

CODEXPRO_READY_RE = re.compile(r"\[CodexPro\] HTTP MCP listening on http://127\.0\.0\.1:\d+/mcp")


def redact_line(line: str, secrets: tuple[str, ...] = ()) -> str:
    """Mask secret values and common sensitive marker words in a log line."""
    masked = line
    for secret in secrets:
        if secret:
            masked = masked.replace(secret, "***")
    masked = re.sub(
        r"(?i)\b(?:key|token|secret|password|auth)(?:[_\-][a-z0-9_]+)?\s*=\s*\S+",
        lambda m: m.group(0).rsplit("=", 1)[0] + "=***",
        masked,
    )
    masked = re.sub(r"(?i)(\bbearer\s+)[A-Za-z0-9._\-]{8,}", r"\1***", masked)
    masked = re.sub(r"(?i)(--(?:auth-key|token|secret))\s+\S+", r"\1 ***", masked)
    return masked


def sanitize_cmd_for_log(cmd: list[str], secrets: tuple[str, ...] = ()) -> str:
    """Display a command with token-bearing flags masked."""
    secret_flags = {
        "--auth-key",
        "--token",
        "--secret",
        "WINDOWS_MCP_AUTH_KEY=",
        "CODEXPRO_WINDOWS_BRIDGE_TOKEN=",
        "CODEXPRO_HTTP_TOKEN=",
    }
    out: list[str] = []
    for i, part in enumerate(cmd):
        if part in secrets or part in secret_flags or i > 0 and cmd[i - 1] in ("--auth-key", "--token", "--secret"):
            out.append("***")
        else:
            out.append(part)
    return " ".join(out)


@dataclass
class ProcessLog:
    """Thread-safe ring buffer of recent output lines."""

    lines: deque[str] = field(default_factory=lambda: deque(maxlen=2000))
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def append(self, line: str) -> None:
        with self.lock:
            self.lines.append(line)

    def tail(self, count: int = 200) -> str:
        with self.lock:
            return "".join(list(self.lines)[-count:])

    def clear(self) -> None:
        with self.lock:
            self.lines.clear()


class EngineState(StrEnum):
    """Service state labels used by the UI status chip and state machine."""

    IDLE = "未启动"
    STARTING = "启动中"
    READY = "已连接"
    STOPPING = "停止中"
    ERROR = "失败"


class SpawnError(RuntimeError):
    """Raised when an engine binary or artifact cannot be used."""


class BaseEngineProcess:
    """Small subprocess wrapper with a background line reader."""

    def __init__(
        self,
        cmd: list[str],
        env: dict[str, str] | None = None,
        secrets: tuple[str, ...] = (),
        cwd: Path | None = None,
        log_file: Path | None = None,
    ) -> None:
        self.cmd = cmd
        self.env = env
        self.secrets = secrets
        self.log = ProcessLog()
        effective_env = {**os.environ, **(env or {})}
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=effective_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **popen_platform_kwargs(new_session=True),
        )
        self._file = log_file
        if self._file is not None:
            self._file.parent.mkdir(parents=True, exist_ok=True)
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self) -> None:
        assert self._proc.stdout is not None
        try:
            for raw in iter(self._proc.stdout.readline, ""):
                safe = redact_line(raw.rstrip(), self.secrets)
                self.log.append(safe + "\n")
                if self._file is not None:
                    try:
                        with self._file.open("a", encoding="utf-8") as fh:
                            fh.write(safe + "\n")
                    except OSError:
                        pass
        except (ValueError, OSError):
            pass

    @property
    def is_running(self) -> bool:
        return self._proc.poll() is None

    @property
    def pid(self) -> int:
        return self._proc.pid

    @property
    def returncode(self) -> int | None:
        """Return the child exit code after termination, else ``None``."""
        return self._proc.poll()

    def drain_output(self, timeout_seconds: float) -> None:
        """Let the output reader consume the terminal diagnostic, within budget."""
        self._reader.join(timeout=max(0.0, timeout_seconds))

    def record_event(self, message: str) -> None:
        """Append one timestamped lifecycle event to memory and the process log."""
        safe = redact_line(message.rstrip(), self.secrets)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        line = f"[{stamp}] [MCPDevBridge] {safe}\n"
        self.log.append(line)
        if self._file is not None:
            try:
                with self._file.open("a", encoding="utf-8") as fh:
                    fh.write(line)
            except OSError:
                pass

    def stop(
        self,
        timeout_seconds: float = 8.0,
        *,
        terminate_descendants: bool = False,
    ) -> None:
        # Launcher-style processes such as uvx may have a live service several
        # generations below them. On Windows, terminating only the launcher
        # can orphan that service and leave its listener behind.
        root_running = self._proc.poll() is None
        if terminate_descendants and IS_WINDOWS:
            # Never target a stale PID after the owned root has already exited.
            # Windows can reuse process IDs, so descendant recovery without a live
            # ownership anchor must fail safe rather than risk killing another app.
            if not root_running:
                return
            from .shell import kill_process_tree

            if not kill_process_tree(self._proc.pid):
                raise RuntimeError(
                    f"Failed to terminate owned process tree rooted at PID {self._proc.pid}."
                )
            try:
                self._proc.wait(timeout=timeout_seconds)
            except Exception as exc:
                if self._proc.poll() is None:
                    raise RuntimeError(
                        f"Owned process tree rooted at PID {self._proc.pid} did not exit."
                    ) from exc
            if self._proc.poll() is None:
                raise RuntimeError(
                    f"Owned process tree rooted at PID {self._proc.pid} did not exit."
                )
            return
        if self._proc.poll() is not None:
            return
        try:
            self._proc.terminate()
            self._proc.wait(timeout=timeout_seconds)
        except Exception:
            try:
                from .shell import kill_process_tree

                kill_process_tree(self._proc.pid)
            except Exception:
                with contextlib.suppress(Exception):
                    self._proc.kill()


def port_listening(port: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    """Cheap TCP probe used for readiness checks."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex((host, port)) == 0
    except OSError:
        return False


def wait_port(
    port: int,
    timeout_seconds: float = 30.0,
    interval: float = READY_POLL_INTERVAL_SECONDS,
) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if port_listening(port):
            return True
        time.sleep(interval)
    return False


def _runtime_candidates(filename: str) -> list[Path]:
    """Return private portable runtime locations in priority order."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "runtime" / filename)
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend(
            (
                exe_dir / "_internal" / "runtime" / filename,
                exe_dir / "runtime" / filename,
            )
        )
    candidates.append(Path(__file__).resolve().parents[2] / ".tools" / filename)
    return candidates


def _find_runtime(filename: str, *, env_var: str, path_names: tuple[str, ...]) -> str:
    explicit = os.environ.get(env_var, "").strip()
    if explicit and Path(explicit).is_file():
        return str(Path(explicit).resolve())
    for candidate in _runtime_candidates(filename):
        if candidate.is_file():
            return str(candidate.resolve())
    for name in path_names:
        found = shutil.which(name)
        if found:
            return found
    return ""


def find_node() -> str:
    return _find_runtime(
        runtime_filename("node"),
        env_var="MCPDEVBRIDGE_NODE_EXE",
        path_names=("node", "node.exe"),
    )


def find_uvx() -> str:
    return _find_runtime(
        runtime_filename("uvx"),
        env_var="MCPDEVBRIDGE_UVX_EXE",
        path_names=("uvx", "uvx.exe"),
    )


def build_codex_env(
    root: str,
    *,
    permission_mode: str,
    token: str,
    windows_token: str | None = None,
    tool_mode: str = "standard",
    execution_profile: str = "developer",
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build the environment for the CodexPro fork.

    The token travels only here; it is never written to logs or state files.
    """
    mode = (permission_mode or "workspace").lower()
    write_mode = {"read_only": "off", "workspace": "workspace", "system": "workspace"}.get(
        mode, "workspace"
    )
    if mode == "read_only":
        bash_mode, tool = "off", "minimal"
    elif mode == "system":
        bash_mode, tool = "full", "full"
    else:
        # workspace 权限下按执行档位映射：developer（默认）→ CodexPro
        # safe-bash 允许 pytest/pyright/ruff/git 等开发命令；safe → 保持
        # 原 allowlist（“当前行为”）。
        bash_mode = "developer" if execution_profile == "developer" else "safe"
        tool = tool_mode
    env: dict[str, str] = {
        "CODEXPRO_HTTP_TOKEN": token,
        "CODEXPRO_ROOT": root,
        "CODEXPRO_ALLOWED_ROOTS": root,
        "CODEXPRO_SYSTEM_ACCESS": "1" if mode == "system" else "0",
        "CODEXPRO_WRITE_MODE": write_mode,
        "CODEXPRO_BASH_MODE": bash_mode,
        "CODEXPRO_TOOL_MODE": tool,
        # Windows 桥接权限档位：完全访问 → 全部工具；其余 → desktop_ui 白名单。
        "CODEXPRO_WINDOWS_PROFILE": "system_full" if mode == "system" else "desktop_ui",
        # Explicit in both normal and elevated launches; never probe another
        # project's default bridge when this project's Windows control is off.
        "CODEXPRO_WINDOWS_ENABLED": "1" if windows_token else "0",
        "CODEXPRO_TUNNEL_MODE": "0",
        "CODEXPRO_HOST": "127.0.0.1",
    }
    if windows_token:
        env["CODEXPRO_WINDOWS_BRIDGE_TOKEN"] = windows_token
    # Detect best Windows shell for CodexPro command execution
    from .shell import default_shell
    try:
        default = default_shell()
        env["CODEXPRO_SHELL"] = default.kind
    except Exception:
        env["CODEXPRO_SHELL"] = "powershell"
    if extra:
        env.update(extra)
    return env


def build_codex_cmd(node_exe: str, http_js: Path, root: str, port: int) -> list[str]:
    return [node_exe, str(http_js), "--root", root, "--port", str(port)]


class EngineManager:
    """Shared lifecycle for a managed engine subprocess."""

    def __init__(self, executable: str, label: str) -> None:
        self.executable = executable
        self.label = label
        self._proc: BaseEngineProcess | None = None
        self._state = EngineState.IDLE
        self._error: str | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------- state
    @property
    def state(self) -> EngineState:
        with self._lock:
            proc = self._proc
            if (
                self._state in (EngineState.STARTING, EngineState.READY)
                and proc is not None
                and not proc.is_running
            ):
                exit_code = proc.returncode
                self._state = EngineState.ERROR
                self._error = f"{self.label} 进程已退出（exit={exit_code}）。"
                proc.record_event(
                    f"engine_exit label={self.label} pid={proc.pid} exit={exit_code}"
                )
            return self._state

    @property
    def error(self) -> str | None:
        with self._lock:
            return self._error

    @property
    def pid(self) -> int | None:
        proc = self._proc
        return proc.pid if proc is not None else None

    @property
    def is_running(self) -> bool:
        proc = self._proc
        return proc is not None and proc.is_running

    def _set_state(self, state: EngineState, error: str | None = None) -> None:
        with self._lock:
            self._state = state
            self._error = error

    # ------------------------------------------------------------- logs
    def log_tail(self, count: int = 200) -> str:
        proc = self._proc
        return proc.log.tail(count) if proc is not None else "(尚无输出)"

    # ------------------------------------------------------------- proc
    def _spawn(
        self,
        cmd: list[str],
        env: dict[str, str],
        secrets: tuple[str, ...],
        log_file: Path | None,
    ) -> BaseEngineProcess:
        proc = BaseEngineProcess(cmd, env=env, secrets=secrets, log_file=log_file)
        self._proc = proc
        return proc

    def stop(self, timeout_seconds: float = 8.0) -> None:
        self._set_state(EngineState.STOPPING)
        proc = self._proc
        if proc is not None:
            proc.stop(timeout_seconds=timeout_seconds)
        self._proc = None
        self._set_state(EngineState.IDLE)

    def _fail(self, message: str) -> None:
        self._set_state(EngineState.ERROR, message)
        proc = self._proc
        self._proc = None
        if proc is not None:
            with contextlib.suppress(Exception):
                proc.stop(timeout_seconds=5)


class CodexProManager(EngineManager):
    """Owns the CodexPro HTTP engine subprocess (fixed local port."""

    def __init__(
        self,
        *,
        node_exe: str = "",
        dist_dir: Path | None = None,
        log_dir: Path | None = None,
        port: int = CODEXPRO_LOCAL_PORT,
        timeout_seconds: float = DEFAULT_ENGINE_START_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(node_exe or find_node(), "CodexPro")
        if not self.executable:
            raise SpawnError("未找到 Node.js 运行组件。正式安装版已内置 Node.js；请重新安装 MCP DevBridge，源码开发环境可设置 MCPDEVBRIDGE_NODE_EXE 或加入 PATH。")
        self._explicit_dist_dir = dist_dir
        self.log_dir = Path(log_dir or constants.process_log_dir())
        self.port = port
        self.timeout = timeout_seconds
        self._probe_token = ""

    def _candidate_dist_dirs(self, root: str | None = None) -> list[Path]:
        """Candidate CodexPro build dirs across runtime layouts (dedup'd).

        Order: explicit (tests) -> env ``CODEXPRO_DIST_DIR`` -> bundled copy
        (PyInstaller ``_MEIPASS``) -> exe-adjacent copy -> source tree -> the
        project root's ``third_party/codexpro/dist`` -> ProgramData location.
        """
        candidates: list[Path] = []
        if self._explicit_dist_dir is not None:
            candidates.append(self._explicit_dist_dir)
        env_dir = os.environ.get("CODEXPRO_DIST_DIR")
        if env_dir:
            candidates.append(Path(env_dir))
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "third_party" / "codexpro" / "dist")
            candidates.append(Path(sys.executable).resolve().parent.parent / "third_party" / "codexpro" / "dist")
        candidates.append(Path(__file__).resolve().parents[2] / "third_party" / "codexpro" / "dist")
        if root:
            candidates.append(Path(root) / "third_party" / "codexpro" / "dist")
        candidates.append(
            Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "LocalDevMCPBridge" / "third_party" / "codexpro" / "dist"
        )
        seen: set[Path] = set()
        result: list[Path] = []
        for candidate in candidates:
            candidate = candidate.resolve()
            if candidate not in seen:
                seen.add(candidate)
                result.append(candidate)
        return result

    def _find_http_js(self, root: str | None = None) -> Path:
        """Pick a CodexPro dist whose ``http.js`` exists, preferring one whose
        sibling ``node_modules`` is present (ESM deps resolve up from dist).

        An explicitly configured dist dir is authoritative: no fallback, so a
        missing build there fails loudly (tests rely on this)."""
        if self._explicit_dist_dir is not None:
            return self._explicit_dist_dir / "http.js"
        fallback = None
        for candidate in self._candidate_dist_dirs(root):
            http_js = candidate / "http.js"
            if not http_js.is_file():
                continue
            if (candidate.parent / "node_modules").is_dir():
                return http_js
            if fallback is None:
                fallback = http_js
        if fallback is not None:
            return fallback
        return self._candidate_dist_dirs(root)[0] / "http.js"

    def start(
        self,
        root: str,
        token: str,
        *,
        permission_mode: str = "workspace",
        windows_token: str | None = None,
        execution_profile: str = "developer",
        extra_env: dict[str, str] | None = None,
    ) -> None:
        if self.is_running:
            return
        if not token or len(token) < 24:
            self._fail("CodexPro 访问令牌长度不足（至少 24 字节）。")
            raise SpawnError("CodexPro 访问令牌长度不足。")
        self.dist_dir = self._find_http_js(root).parent
        http_js = self.dist_dir / "http.js"
        if not http_js.is_file():
            self._fail(
                f"CodexPro 构建产物缺失：{http_js}"
                "（请确认 third_party/codexpro 已执行 npm ci 与 npm run build，"
                "或设置环境变量 CODEXPRO_DIST_DIR 指向构建产物目录）"
            )
            raise SpawnError("CodexPro 构建产物缺失。")
        if port_listening(self.port):
            self._fail(f"CodexPro 本机端口 {self.port} 已被其他进程占用。")
            raise SpawnError(f"CodexPro 本机端口 {self.port} 已被其他进程占用。")
        env = build_codex_env(
            root,
            permission_mode=permission_mode,
            token=token,
            windows_token=windows_token,
            execution_profile=execution_profile,
            extra=extra_env,
        )
        cmd = build_codex_cmd(self.executable, http_js, root, self.port)
        self._probe_token = token
        self._set_state(EngineState.STARTING)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._spawn(cmd, env, (token, windows_token or ""), self.log_dir / "codexpro.log")

    def _mcp_ready_probe(self) -> tuple[bool, str]:
        if not self._probe_token:
            return False, "MCP probe credential is unavailable"
        from .selftest import run_selftest

        try:
            result = run_selftest(
                f"http://127.0.0.1:{self.port}/mcp",
                self._probe_token,
                timeout=3.0,
            )
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        if result.ok:
            return True, "ok"
        return False, result.error or "initialize/tools-list/read-only canary failed"

    def wait_ready(self, timeout_seconds: float | None = None) -> bool:
        deadline = time.monotonic() + (timeout_seconds or self.timeout)
        last_detail = "listener not ready"
        while time.monotonic() < deadline:
            proc = self._proc
            if proc is None:
                self._probe_token = ""
                return False
            if not proc.is_running:
                self._probe_token = ""
                self._fail("CodexPro process exited before MCP readiness.")
                return False
            listener_ready = bool(CODEXPRO_READY_RE.search(proc.log.tail(50))) or port_listening(self.port)
            if listener_ready:
                ok, detail = self._mcp_ready_probe()
                last_detail = detail
                if ok:
                    self._probe_token = ""
                    self._set_state(EngineState.READY)
                    return True
            time.sleep(READY_POLL_INTERVAL_SECONDS)
        self._probe_token = ""
        self._fail(
            f"CodexPro MCP readiness timed out after {timeout_seconds or self.timeout} seconds: {last_detail}"
        )
        return False

    def stop(self, timeout_seconds: float = 8.0) -> None:
        try:
            super().stop(timeout_seconds=timeout_seconds)
        finally:
            self._probe_token = ""


class WindowsBridgeManager(EngineManager):
    """Owns the uvx-run Windows-MCP bridge process (loopback only)."""

    def __init__(
        self,
        *,
        uvx_exe: str = "",
        log_dir: Path | None = None,
        port: int = WINDOWS_BRIDGE_PORT,
        timeout_seconds: float = DEFAULT_WINDOWS_START_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(uvx_exe or find_uvx(), "Windows-MCP")
        if not self.executable:
            raise SpawnError("未找到 uv/uvx 运行组件。正式安装版已内置；请重新安装 MCP DevBridge，源码开发环境可设置 MCPDEVBRIDGE_UVX_EXE 或加入 PATH。")
        self.log_dir = Path(log_dir or constants.process_log_dir())
        self.port = port
        self.timeout = timeout_seconds
        self._lifecycle_lock = threading.RLock()
        self._cache_first = False

    def start(self, token: str, extra_env: dict[str, str] | None = None) -> None:
        with self._lifecycle_lock:
            if self.is_running:
                return
            if len(token or "") < 24:
                self._fail("Windows 桥接令牌长度不足（至少 24 字节）。")
                raise SpawnError("Windows 桥接令牌长度不足。")
            cmd = [
                self.executable,
                "--from",
                f"windows-mcp=={WINDOWS_MCP_PINNED_VERSION}",
                "windows-mcp",
                "serve",
                "--transport",
                "streamable-http",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
            ]
            if port_listening(self.port):
                self._fail(f"Windows-MCP 本机端口 {self.port} 已被其他进程占用。")
                raise SpawnError(f"Windows-MCP 本机端口 {self.port} 已被其他进程占用。")
            env = {
                "ANONYMIZED_TELEMETRY": "false",
                "WINDOWS_MCP_AUTH_KEY": token,
                "PYTHONIOENCODING": "utf-8",
                **(extra_env or {}),
            }
            # Preserve an explicitly configured uv offline preference.
            self._cache_first = "UV_OFFLINE" not in env and "UV_OFFLINE" not in os.environ
            if self._cache_first:
                env["UV_OFFLINE"] = "1"
            self._set_state(EngineState.STARTING)
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self._spawn(cmd, env, (token,), self.log_dir / "windows_mcp.log")

    def _fail(self, message: str) -> None:
        with self._lifecycle_lock:
            self._cache_first = False
            self._set_state(EngineState.ERROR, message)
            proc = self._proc
            if proc is None:
                return
            try:
                proc.stop(timeout_seconds=5, terminate_descendants=True)
            except Exception as exc:
                self._set_state(
                    EngineState.ERROR,
                    f"{message}；进程树清理失败：{type(exc).__name__}: {exc}",
                )
                proc.record_event(
                    f"windows_tree_cleanup_failed pid={proc.pid} error={type(exc).__name__}"
                )
                return
            if self._proc is proc:
                self._proc = None

    def wait_ready(self, timeout_seconds: float | None = None) -> bool:
        with self._lifecycle_lock:
            expected_proc = self._proc
        if expected_proc is None:
            return False
        deadline = time.monotonic() + (timeout_seconds or self.timeout)
        while time.monotonic() < deadline:
            # A stop/start can replace the managed process while an older
            # readiness waiter is still alive. A stale waiter must never
            # publish state for, or terminate, the replacement generation.
            with self._lifecycle_lock:
                if self._proc is not expected_proc:
                    return False
                if not expected_proc.is_running:
                    # Retry online only for uv's confirmed offline resolution
                    # failure, not an application error or an occupied port.
                    remaining = deadline - time.monotonic()
                    if (
                        remaining > 0
                        and self._cache_first
                        and expected_proc.returncode == 1
                    ):
                        expected_proc.drain_output(min(0.5, remaining))
                        diagnostic = expected_proc.log.tail(40)
                        missing = (
                            "No solution found when resolving tool dependencies" in diagnostic
                            and "Packages were unavailable because the network was disabled" in diagnostic
                        )
                        if missing and not port_listening(self.port) and time.monotonic() < deadline:
                            expected_proc.record_event("windows_cache_miss: preparing pinned dependency online once")
                            self._cache_first = False
                            env = dict(expected_proc.env or {})
                            env.pop("UV_OFFLINE", None)
                            self._set_state(EngineState.STARTING)
                            try:
                                expected_proc = self._spawn(
                                    expected_proc.cmd, env, expected_proc.secrets,
                                    self.log_dir / "windows_mcp.log",
                                )
                            except Exception as exc:
                                self._fail(f"Windows-MCP 依赖准备失败：{type(exc).__name__}。")
                                return False
                            continue
                    self._fail("Windows-MCP 进程提前退出。")
                    return False
            if port_listening(self.port):
                with self._lifecycle_lock:
                    if self._proc is expected_proc:
                        self._cache_first = False
                        self._set_state(EngineState.READY)
                        return True
                    return False
            time.sleep(READY_POLL_INTERVAL_SECONDS)
        with self._lifecycle_lock:
            if self._proc is expected_proc:
                self._fail(f"Windows-MCP 启动超时（{timeout_seconds or self.timeout} 秒）。")
        return False

    def stop(self, timeout_seconds: float = 8.0) -> None:
        with self._lifecycle_lock:
            self._cache_first = False
            self._set_state(EngineState.STOPPING)
            proc = self._proc
            if proc is not None:
                try:
                    proc.stop(timeout_seconds=timeout_seconds, terminate_descendants=True)
                except Exception as exc:
                    self._set_state(
                        EngineState.ERROR,
                        f"Windows-MCP 进程树停止失败：{type(exc).__name__}: {exc}",
                    )
                    raise
            if self._proc is proc:
                self._proc = None
            self._set_state(EngineState.IDLE)


__all__ = [
    "CODEXPRO_LOCAL_PORT",
    "WINDOWS_BRIDGE_PORT",
    "WINDOWS_MCP_PINNED_VERSION",
    "BUNDLED_NODE_VERSION",
    "BUNDLED_UV_VERSION",
    "EngineState",
    "ProcessLog",
    "SpawnError",
    "redact_line",
    "sanitize_cmd_for_log",
    "port_listening",
    "wait_port",
    "find_node",
    "find_uvx",
    "build_codex_env",
    "build_codex_cmd",
    "CodexProManager",
    "WindowsBridgeManager",
]