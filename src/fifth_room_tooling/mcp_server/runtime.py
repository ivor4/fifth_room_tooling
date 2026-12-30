"""Background Uvicorn runtime hosting the embedded Streamable HTTP MCP server."""

import asyncio
import contextlib
import json
import os
import socket
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings

from fifth_room_tooling.config import (
    DEFAULT_MCP_HOST,
    DEFAULT_MCP_PATH,
    DEFAULT_MCP_PORT,
    DEFAULT_MCP_WEBSITE_URL,
)
from fifth_room_tooling.mcp_server.backend import McpBackend
from fifth_room_tooling.mcp_server.server import create_mcp_server

DEFAULT_DISCOVERY_FILE: Path = Path.home() / ".fifth_room_tooling" / "mcp_server.json"
DEFAULT_MCP_PROTOCOL_VERSION: str = "2025-03-26"


def _perform_initialize_self_check(url: str, *, timeout_s: float = 3.0) -> str:
    """Verify the live server completes MCP initialize -> initialized -> DELETE cleanly."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": DEFAULT_MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {
                "name": "fifth-room-tooling-selfcheck",
                "version": "1.0.0",
            },
        },
    }
    init_req = urllib.request.Request(
        url,
        data=json.dumps(init_payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        method="POST",
    )
    with opener.open(init_req, timeout=timeout_s) as resp:
        if resp.status != 200:
            raise RuntimeError(f"MCP initialize returned HTTP {resp.status}")
        session_id = resp.headers.get("Mcp-Session-Id")
        if not session_id:
            raise RuntimeError("MCP initialize response did not include Mcp-Session-Id header")
        body: dict[str, Any] = json.loads(resp.read().decode("utf-8"))

    result = body.get("result")
    if not isinstance(result, dict):
        raise RuntimeError(f"MCP initialize returned invalid payload: {body}")
    server_info = result.get("serverInfo")
    if not isinstance(server_info, dict) or server_info.get("name") != "fifth-room-tooling":
        raise RuntimeError(f"Unexpected MCP serverInfo in initialize response: {server_info}")
    protocol_version = str(result.get("protocolVersion") or DEFAULT_MCP_PROTOCOL_VERSION)

    # Complete the handshake with notifications/initialized, then close the self-check session
    try:
        initialized_payload = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        }
        notif_req = urllib.request.Request(
            url,
            data=json.dumps(initialized_payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Mcp-Session-Id": session_id,
                "MCP-Protocol-Version": protocol_version,
            },
            method="POST",
        )
        with opener.open(notif_req, timeout=timeout_s) as notif_resp:
            if notif_resp.status not in (200, 202):
                raise RuntimeError(
                    f"MCP notifications/initialized returned HTTP {notif_resp.status}"
                )
    finally:
        del_req = urllib.request.Request(
            url,
            headers={
                "Mcp-Session-Id": session_id,
                "MCP-Protocol-Version": protocol_version,
            },
            method="DELETE",
        )
        try:
            with opener.open(del_req, timeout=timeout_s):
                pass
        except urllib.error.URLError:
            pass

    return protocol_version


class EmbeddedMcpServer:
    """Runs the Fifth Room MCP Streamable HTTP server in a daemon thread without blocking Qt."""

    def __init__(
        self,
        backend: McpBackend,
        *,
        host: str = DEFAULT_MCP_HOST,
        port: int = DEFAULT_MCP_PORT,
        path: str = DEFAULT_MCP_PATH,
        website_url: str = DEFAULT_MCP_WEBSITE_URL,
        write_discovery_file: bool = True,
        discovery_file: Path = DEFAULT_DISCOVERY_FILE,
        verify_initialize: bool = True,
        graceful_shutdown_timeout_s: int = 1,
    ) -> None:
        self._backend = backend
        self._host = host
        self._requested_port = port
        self._bound_port: int | None = None
        self._path = path if path.startswith("/") else f"/{path}"
        self._website_url = website_url
        self._write_discovery_file = write_discovery_file
        self._discovery_file = discovery_file
        self._verify_initialize = verify_initialize
        self._graceful_shutdown_timeout_s = graceful_shutdown_timeout_s

        self._thread: threading.Thread | None = None
        self._uvicorn_server: uvicorn.Server | None = None
        self._socket: socket.socket | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._serve_task: asyncio.Task[None] | None = None
        self._started_event = threading.Event()
        self._startup_error: BaseException | None = None
        self._negotiated_protocol_version: str | None = None
        self._initialized_ok: bool = False

    @property
    def host(self) -> str:
        """Return the configured bind host (always loopback by default)."""
        return self._host

    @property
    def port(self) -> int:
        """Return the bound TCP port (or requested port before start)."""
        return self._bound_port if self._bound_port is not None else self._requested_port

    @property
    def path(self) -> str:
        """Return the Streamable HTTP endpoint path (default '/mcp')."""
        return self._path

    @property
    def url(self) -> str:
        """Return the full Streamable HTTP URL for clients like Google Antigravity."""
        return f"http://{self._host}:{self.port}{self._path}"

    @property
    def protocol_version(self) -> str | None:
        """Return the negotiated MCP protocol version verified at startup, if available."""
        return self._negotiated_protocol_version

    @property
    def is_initialized(self) -> bool:
        """Return True when the server passed its startup MCP initialize handshake."""
        return self.is_running and self._initialized_ok

    @property
    def is_running(self) -> bool:
        """Return True when the background Uvicorn thread is alive and serving."""
        return (
            self._thread is not None
            and self._thread.is_alive()
            and self._uvicorn_server is not None
            and bool(self._uvicorn_server.started)
        )

    def _build_transport_security(self, bound_port: int) -> TransportSecuritySettings:
        allowed_hosts = [
            f"127.0.0.1:{bound_port}",
            f"localhost:{bound_port}",
            "127.0.0.1",
            "localhost",
        ]
        if self._host not in ("127.0.0.1", "localhost"):
            allowed_hosts.extend([f"{self._host}:{bound_port}", self._host])

        allowed_origins = [
            f"http://127.0.0.1:{bound_port}",
            f"http://localhost:{bound_port}",
            "http://127.0.0.1",
            "http://localhost",
        ]
        return TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            allowed_origins=allowed_origins,
        )

    def _write_discovery(self) -> None:
        if not self._write_discovery_file:
            return
        try:
            self._discovery_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "name": "fifth-room-tooling",
                "host": self._host,
                "port": self.port,
                "path": self._path,
                "url": self.url,
                "website_url": self._website_url,
                "protocol_version": self._negotiated_protocol_version,
                "pid": os.getpid(),
            }
            self._discovery_file.write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _remove_discovery(self) -> None:
        if not self._write_discovery_file:
            return
        try:
            if self._discovery_file.exists():
                raw = json.loads(self._discovery_file.read_text(encoding="utf-8"))
                if raw.get("pid") == os.getpid():
                    self._discovery_file.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass

    def start(self, *, timeout_s: float = 5.0) -> str:
        """Bind the loopback socket, start Uvicorn in a daemon thread, and return the MCP URL."""
        if self.is_running:
            return self.url

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self._host, self._requested_port))
            sock.listen(64)
            bound_port = int(sock.getsockname()[1])
        except OSError:
            sock.close()
            raise

        self._socket = sock
        self._bound_port = bound_port
        self._started_event.clear()
        self._startup_error = None
        self._negotiated_protocol_version = None
        self._initialized_ok = False

        mcp = create_mcp_server(
            self._backend,
            server_url=self.url,
            website_url=self._website_url,
        )
        asgi_app = mcp.streamable_http_app(
            streamable_http_path=self._path,
            json_response=True,
            stateless_http=False,
            max_sessions=128,
            host=self._host,
            transport_security=self._build_transport_security(bound_port),
        )

        uv_config = uvicorn.Config(
            app=asgi_app,
            host=self._host,
            port=bound_port,
            log_level="warning",
            access_log=False,
            lifespan="on",
            timeout_graceful_shutdown=self._graceful_shutdown_timeout_s,
            timeout_keep_alive=5,
        )
        uv_server = uvicorn.Server(uv_config)
        self._uvicorn_server = uv_server

        def _runner() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop

            async def _serve_and_signal() -> None:
                serve_task = asyncio.create_task(uv_server.serve(sockets=[sock]))
                self._serve_task = serve_task
                while not uv_server.started and not serve_task.done():
                    await asyncio.sleep(0.01)
                self._started_event.set()
                with contextlib.suppress(asyncio.CancelledError):
                    await serve_task

            try:
                loop.run_until_complete(_serve_and_signal())
            except BaseException as exc:  # pragma: no cover - defensive guard
                self._startup_error = exc
                self._started_event.set()
            finally:
                try:
                    pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                    loop.close()
                finally:
                    self._loop = None
                    self._serve_task = None
                    with contextlib.suppress(OSError):
                        sock.close()

        thread = threading.Thread(
            target=_runner,
            name=f"fifth-room-mcp-{bound_port}",
            daemon=True,
        )
        self._thread = thread
        thread.start()

        if not self._started_event.wait(timeout=timeout_s):
            self.stop()
            raise TimeoutError(f"Timed out waiting for embedded MCP server to start on {self.url}.")
        if self._startup_error is not None:
            err = self._startup_error
            self.stop()
            raise RuntimeError(f"Failed to start embedded MCP server on {self.url}: {err}") from err

        if self._verify_initialize:
            try:
                self._negotiated_protocol_version = _perform_initialize_self_check(
                    self.url,
                    timeout_s=min(timeout_s, 3.0),
                )
                self._initialized_ok = True
            except Exception as exc:
                self.stop()
                raise RuntimeError(
                    f"Embedded MCP server on {self.url} failed initialize self-check: {exc}"
                ) from exc

        self._write_discovery()
        return self.url

    def _force_cancel_loop(self) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return

        def _cancel_all() -> None:
            if self._serve_task is not None and not self._serve_task.done():
                self._serve_task.cancel()
            current = asyncio.current_task()
            for task in asyncio.all_tasks():
                if task is not current and not task.done():
                    task.cancel()

        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(_cancel_all)

    def stop(self, *, timeout_s: float = 3.0) -> None:
        """Gracefully shut down Uvicorn (escalating to force exit on stuck streams) and join."""
        server = self._uvicorn_server
        thread = self._thread
        sock = self._socket
        loop = self._loop

        if server is not None:
            server.should_exit = True
            if loop is not None and not loop.is_closed():
                with contextlib.suppress(RuntimeError):
                    loop.call_soon_threadsafe(lambda: None)

        if thread is not None and thread.is_alive():
            graceful_wait = min(max(timeout_s * 0.6, 0.5), 1.5)
            thread.join(timeout=graceful_wait)
            if thread.is_alive():
                if server is not None:
                    server.force_exit = True
                if sock is not None:
                    with contextlib.suppress(OSError):
                        sock.close()
                self._force_cancel_loop()
                remaining = max(0.5, timeout_s - graceful_wait)
                thread.join(timeout=remaining)

        if sock is not None:
            with contextlib.suppress(OSError):
                sock.close()

        self._uvicorn_server = None
        self._thread = None
        self._socket = None
        self._loop = None
        self._serve_task = None
        self._initialized_ok = False
        self._negotiated_protocol_version = None
        self._remove_discovery()
