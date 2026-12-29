"""Background Uvicorn runtime hosting the embedded Streamable HTTP MCP server."""

import asyncio
import json
import os
import socket
import threading
from pathlib import Path

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings

from fifth_room_tooling.config import DEFAULT_MCP_HOST, DEFAULT_MCP_PATH, DEFAULT_MCP_PORT
from fifth_room_tooling.mcp_server.backend import McpBackend
from fifth_room_tooling.mcp_server.server import create_mcp_server

DEFAULT_DISCOVERY_FILE: Path = Path.home() / ".fifth_room_tooling" / "mcp_server.json"


class EmbeddedMcpServer:
    """Runs the Fifth Room MCP Streamable HTTP server in a daemon thread without blocking Qt."""

    def __init__(
        self,
        backend: McpBackend,
        *,
        host: str = DEFAULT_MCP_HOST,
        port: int = DEFAULT_MCP_PORT,
        path: str = DEFAULT_MCP_PATH,
        write_discovery_file: bool = True,
        discovery_file: Path = DEFAULT_DISCOVERY_FILE,
    ) -> None:
        self._backend = backend
        self._host = host
        self._requested_port = port
        self._bound_port: int | None = None
        self._path = path if path.startswith("/") else f"/{path}"
        self._write_discovery_file = write_discovery_file
        self._discovery_file = discovery_file

        self._thread: threading.Thread | None = None
        self._uvicorn_server: uvicorn.Server | None = None
        self._socket: socket.socket | None = None
        self._started_event = threading.Event()
        self._startup_error: BaseException | None = None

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

        mcp = create_mcp_server(self._backend, server_url=self.url)
        asgi_app = mcp.streamable_http_app(
            streamable_http_path=self._path,
            json_response=True,
            stateless_http=True,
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
        )
        uv_server = uvicorn.Server(uv_config)
        self._uvicorn_server = uv_server

        def _runner() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def _serve_and_signal() -> None:
                serve_task = asyncio.create_task(uv_server.serve(sockets=[sock]))
                while not uv_server.started and not serve_task.done():
                    await asyncio.sleep(0.01)
                self._started_event.set()
                await serve_task

            try:
                loop.run_until_complete(_serve_and_signal())
            except BaseException as exc:  # pragma: no cover - defensive guard
                self._startup_error = exc
                self._started_event.set()
            finally:
                try:
                    loop.close()
                finally:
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
            raise TimeoutError(
                f"Timed out waiting for embedded MCP server to start on {self.url}."
            )
        if self._startup_error is not None:
            err = self._startup_error
            self.stop()
            raise RuntimeError(f"Failed to start embedded MCP server on {self.url}: {err}") from err

        self._write_discovery()
        return self.url

    def stop(self, *, timeout_s: float = 5.0) -> None:
        """Gracefully shut down Uvicorn and join the background server thread."""
        server = self._uvicorn_server
        thread = self._thread
        if server is not None:
            server.should_exit = True
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout_s)
        self._uvicorn_server = None
        self._thread = None
        self._socket = None
        self._remove_discovery()
