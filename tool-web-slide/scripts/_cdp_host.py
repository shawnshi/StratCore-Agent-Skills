#!/usr/bin/env python3
"""
Zero-Dependency Cross-Platform Headless Chromium CDP Client for tool-web-slide (v4.0).

Eliminates `selenium` and `Pillow` dependencies on Windows/macOS/Linux by speaking RFC 6455 WebSocket +
Chrome DevTools Protocol (`Emulation.setDeviceMetricsOverride`, `Runtime.evaluate`, `Page.captureScreenshot`)
directly over Python standard library sockets. Strictly enforces C-ERR-01 (raises typed RuntimeError rather
than silently swallowing browser/probe failures).
"""

from __future__ import annotations
import base64
from collections import deque
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from typing import Any


class BrowserUnavailableError(RuntimeError):
    """Raised when no local Chromium/Chrome/Edge binary can be located."""


def configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def find_chromium_binary() -> str | None:
    env_bin = os.environ.get("CHROME_BIN") or os.environ.get("CHROMIUM_BIN")
    if env_bin and Path(env_bin).is_file():
        return str(Path(env_bin).resolve())

    for cmd in ("chromium", "google-chrome", "chromium-browser", "chrome", "msedge", "microsoft-edge"):
        found = shutil.which(cmd)
        if found and Path(found).is_file():
            return found

    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        prog_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        candidates = [
            Path(prog) / "Google/Chrome/Application/chrome.exe",
            Path(prog_x86) / "Google/Chrome/Application/chrome.exe",
            Path(local_app) / "Google/Chrome/Application/chrome.exe" if local_app else None,
            Path(prog_x86) / "Microsoft/Edge/Application/msedge.exe",
            Path(prog) / "Microsoft/Edge/Application/msedge.exe",
        ]
        for c in candidates:
            if c is not None and c.is_file():
                return str(c)
    elif sys.platform == "darwin":
        for mac_p in (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ):
            if Path(mac_p).is_file():
                return mac_p

    return None


class _MiniWebSocket:
    """Minimal RFC 6455 client socket for loopback 127.0.0.1 CDP connections."""

    def __init__(self, ws_url: str, timeout: float = 20.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        host_hdr = f"[{host}]" if (":" in host and not host.startswith("[")) else host

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._leftover = b""
        try:
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            req = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host_hdr}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            self._sock.sendall(req.encode("ascii"))
            header_buf = b""
            while b"\r\n\r\n" not in header_buf:
                chunk = self._sock.recv(4096)
                if not chunk:
                    raise RuntimeError("CDP WebSocket handshake closed unexpectedly.")
                header_buf += chunk
            status_line, self._leftover = header_buf.split(b"\r\n\r\n", 1)
            if b"101" not in status_line.splitlines()[0]:
                raise RuntimeError(f"CDP WebSocket upgrade rejected: {status_line.splitlines()[0]!r}")
        except BaseException:
            self.close()
            raise

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        if self._leftover:
            take = min(n, len(self._leftover))
            buf.extend(self._leftover[:take])
            self._leftover = self._leftover[take:]
        while len(buf) < n:
            chunk = self._sock.recv(max(4096, n - len(buf)))
            if not chunk:
                raise RuntimeError("CDP WebSocket EOF while reading frame.")
            need = n - len(buf)
            if len(chunk) <= need:
                buf.extend(chunk)
            else:
                buf.extend(chunk[:need])
                self._leftover += chunk[need:]
        return bytes(buf)

    def send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask_key = os.urandom(4)
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def recv_text(self, timeout: float | None = None) -> str:
        fragments = bytearray()
        if timeout is not None:
            self._sock.settimeout(max(0.05, timeout))
        try:
            while True:
                b0, b1 = self._recv_exact(2)
                fin = bool(b0 & 0x80)
                opcode = b0 & 0x0F
                masked = bool(b1 & 0x80)
                length = b1 & 0x7F
                if length == 126:
                    (length,) = struct.unpack("!H", self._recv_exact(2))
                elif length == 127:
                    (length,) = struct.unpack("!Q", self._recv_exact(8))
                mask_key = self._recv_exact(4) if masked else b""
                data = self._recv_exact(length)
                if masked:
                    data = bytes(b ^ mask_key[i & 3] for i, b in enumerate(data))
                if opcode == 0x8:
                    try:
                        close_mask = os.urandom(4)
                        close_hdr = bytes([0x88, 0x80]) + close_mask
                        self._sock.sendall(close_hdr)
                    except OSError:
                        pass
                    raise RuntimeError("CDP WebSocket closed by browser.")
                if opcode == 0x9:
                    pong_data = data[:125]
                    pong_mask = os.urandom(4)
                    pong_hdr = bytes([0x8A, 0x80 | len(pong_data)]) + pong_mask
                    pong_body = bytes(b ^ pong_mask[i & 3] for i, b in enumerate(pong_data))
                    self._sock.sendall(pong_hdr + pong_body)
                    continue
                if opcode == 0xA:
                    continue
                if opcode == 0x2:
                    raise RuntimeError("CDP WebSocket received unexpected binary frame.")
                if opcode not in (0x0, 0x1):
                    raise RuntimeError(f"CDP WebSocket unsupported opcode: {opcode}")
                fragments.extend(data)
                if fin:
                    return fragments.decode("utf-8")
        except (socket.timeout, TimeoutError):
            self.close()
            raise RuntimeError("CDP WebSocket timed out waiting for frame.")

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


class CDPSession:
    """Managed headless Chromium process + page-level CDP session."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        scale: float = 1.0,
        browser_bin: str | None = None,
    ) -> None:
        self.width = width
        self.height = height
        self.scale = scale
        self.browser_bin = browser_bin
        self._proc: subprocess.Popen[str] | None = None
        self._profile_dir: tempfile.TemporaryDirectory[str] | None = None
        self._ws: _MiniWebSocket | None = None
        self._msg_id = 0
        self._emulated_features: dict[str, str] = {}

    def __enter__(self) -> "CDPSession":
        if self.browser_bin is not None:
            binary = str(Path(self.browser_bin)) if Path(self.browser_bin).is_file() else None
        else:
            binary = find_chromium_binary()
        if not binary:
            raise BrowserUnavailableError(
                "No local Chrome/Edge/Chromium binary found (set CHROME_BIN or install Chrome/Edge)."
            )
        self._profile_dir = tempfile.TemporaryDirectory(prefix="ws-cdp-")
        try:
            args = [
                binary,
                "--headless=new",
                "--remote-debugging-port=0",
                f"--user-data-dir={self._profile_dir.name}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-gpu",
                "--disable-extensions",
                "--disable-background-networking",
                "--hide-scrollbars",
                f"--window-size={self.width},{self.height}",
            ]
            if sys.platform != "win32":
                args.extend(["--no-sandbox", "--disable-dev-shm-usage"])

            popen_kw: dict[str, Any] = {}
            if sys.platform == "win32":
                popen_kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            else:
                popen_kw["start_new_session"] = True

            self._proc = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                **popen_kw,
            )
            ws_browser_url = ""
            port = 0
            host_str = "127.0.0.1"
            deadline = time.monotonic() + 15.0
            assert self._proc.stderr is not None
            stderr_lines: deque[str] = deque(maxlen=200)
            stderr_cond = threading.Condition()
            stderr_eof = False

            def _pump_stderr() -> None:
                nonlocal stderr_eof
                try:
                    assert self._proc is not None and self._proc.stderr is not None
                    for ln in self._proc.stderr:
                        with stderr_cond:
                            stderr_lines.append(ln)
                            stderr_cond.notify_all()
                except Exception:
                    pass
                finally:
                    with stderr_cond:
                        stderr_eof = True
                        stderr_cond.notify_all()

            threading.Thread(target=_pump_stderr, daemon=True).start()
            while time.monotonic() < deadline:
                with stderr_cond:
                    if not stderr_lines and not stderr_eof:
                        stderr_cond.wait(timeout=max(0.01, min(0.05, deadline - time.monotonic())))
                    line = stderr_lines.popleft() if stderr_lines else None
                    done = stderr_eof and not stderr_lines
                if line is not None:
                    m = re.search(r"DevTools listening on (ws://((?:127\.0\.0\.1|\[::1\])):(\d+)/\S+)", line)
                    if m:
                        ws_browser_url = m.group(1)
                        host_str = m.group(2)
                        port = int(m.group(3))
                        break
                    continue
                if done or self._proc.poll() is not None:
                    break
            if not ws_browser_url:
                raise RuntimeError("Timed out waiting for headless Chromium DevTools port.")

            # Fetch page target WebSocket URL bypassing any system/environment HTTP proxy
            page_ws = ""
            no_proxy_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(30):
                if self._proc.poll() is not None:
                    break
                try:
                    with no_proxy_opener.open(f"http://{host_str}:{port}/json/list", timeout=3) as resp:
                        targets = json.loads(resp.read().decode("utf-8"))
                    for t in targets:
                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                            page_ws = t["webSocketDebuggerUrl"]
                            break
                    if page_ws:
                        break
                except Exception:
                    pass
                time.sleep(0.1)

            if not page_ws:
                raise RuntimeError("Could not attach to a page target in headless Chromium.")

            self._ws = _MiniWebSocket(page_ws)
            self.call("Page.enable")
            self.call("Runtime.enable")
            self.call(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": self.width,
                    "height": self.height,
                    "deviceScaleFactor": self.scale,
                    "mobile": False,
                },
            )
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._ws is not None:
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self.call("Browser.close", timeout=1.5)
                except Exception:
                    pass
            self._ws.close()
            self._ws = None
        if self._proc is not None:
            pid = self._proc.pid
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
            except Exception:
                try:
                    if sys.platform == "win32":
                        subprocess.run(
                            ["taskkill", "/T", "/F", "/PID", str(pid)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=4,
                            check=False,
                        )
                    else:
                        try:
                            os.killpg(os.getpgid(pid), signal.SIGKILL)
                        except Exception:
                            self._proc.kill()
                except Exception:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass
                try:
                    self._proc.wait(timeout=2)
                except Exception:
                    pass
            if self._proc.stderr is not None:
                try:
                    self._proc.stderr.close()
                except Exception:
                    pass
            self._proc = None
        if self._profile_dir is not None:
            for attempt in range(3):
                try:
                    self._profile_dir.cleanup()
                    break
                except Exception:
                    if attempt < 2:
                        time.sleep(0.1)
            self._profile_dir = None

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float = 20.0) -> dict[str, Any]:
        if self._ws is None:
            raise RuntimeError("CDP session is not open.")
        self._msg_id += 1
        req_id = self._msg_id
        deadline = time.monotonic() + timeout
        self._ws.send_text(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                self._ws.close()
                self._ws = None
                raise RuntimeError(f"CDP {method} timed out after {timeout:.1f}s.")
            try:
                raw = self._ws.recv_text(timeout=rem)
            except RuntimeError as exc:
                self._ws = None
                raise RuntimeError(f"CDP {method} failed: {exc}") from exc
            msg = json.loads(raw)
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})

    def set_emulated_media(self, features: dict[str, str]) -> None:
        self._emulated_features.update(features)
        self.call(
            "Emulation.setEmulatedMedia",
            {"features": [{"name": k, "value": v} for k, v in self._emulated_features.items()]},
        )

    def set_reduced_motion(self, enabled: bool = True) -> None:
        self.set_emulated_media({"prefers-reduced-motion": "reduce" if enabled else "no-preference"})

    def set_color_scheme(self, scheme: str) -> None:
        self.set_emulated_media({"prefers-color-scheme": scheme})

    def load_html_file(self, html_path: Path) -> int:
        resolved = html_path.resolve()
        raw_path_str = os.fspath(resolved)
        if raw_path_str.startswith("\\\\?\\"):
            raw_path_str = raw_path_str[4:]
            resolved = Path(raw_path_str)
        uri = resolved.as_uri()
        nav_token = f"cdp-nav-{time.monotonic_ns()}"
        try:
            self.eval_js(f"window.__CDP_PRE_NAV = {json.dumps(nav_token)};")
        except Exception:
            pass
        nav_res = self.call("Page.navigate", {"url": uri})
        if nav_res.get("errorText"):
            raise RuntimeError(f"CDP Page.navigate failed for {uri}: {nav_res['errorText']}")

        ready_expr = (
            f"(function() {{"
            f"  if (window.__CDP_PRE_NAV === {json.dumps(nav_token)}) return {{ ready: false }};"
            f"  if (window.__DECK_ERROR) return {{ error: String(window.__DECK_ERROR) }};"
            f"  const ok = document.readyState === 'complete' && "
            f"    (Boolean(window.__DECK_READY) || (typeof window.__DECK_READY === 'undefined' && Boolean(document.querySelector('.slide'))));"
            f"  return {{ ready: ok }};"
            f"}})()"
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            st = self.eval_js(ready_expr)
            if isinstance(st, dict):
                if st.get("error"):
                    raise RuntimeError(f"Deck boot JS error in {html_path.name}: {st['error']}")
                if st.get("ready"):
                    break
            time.sleep(0.08)

        mounted = int(self.eval_js("document.querySelectorAll('.slide:not(.is-print-clone)').length") or 0)
        if mounted == 0:
            raise RuntimeError(f"Zero .slide elements mounted in browser after loading {html_path.name}.")
        return mounted

    def eval_js(self, expression: str) -> Any:
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
            },
        )
        if "exceptionDetails" in res:
            exc_text = res["exceptionDetails"].get("text", "JS exception")
            exc_desc = res["exceptionDetails"].get("exception", {}).get("description", "")
            raise RuntimeError(f"DOM probe JS error: {exc_text} {exc_desc}".strip())
        return res.get("result", {}).get("value")

    def eval_fn(self, fn_body: str, *args: Any) -> Any:
        args_json = ", ".join(json.dumps(a) for a in args)
        stripped = re.sub(r"^(?:\s*(?://[^\n]*|/\*[\s\S]*?\*/))*\s*", "", fn_body.strip())
        if stripped.startswith(("function", "async function", "async (", "(")):
            expr = f"({stripped})({args_json})"
        else:
            expr = f"(function() {{\n{fn_body}\n}})({args_json})"
        return self.eval_js(expr)

    def goto_slide_sync(self, idx: int) -> bool:
        """Synchronously activate slide `idx`, reveal animated items, and wait 2 animation frames."""
        fn = """
        async function(idx) {
          if (typeof window.goToSlide === 'function') {
            window.goToSlide(idx, { fromSearch: true });
          } else {
            const all = Array.from(document.querySelectorAll('.slide:not(.is-print-clone)'));
            all.forEach((s, i) => {
              const active = i === idx;
              s.classList.toggle('active', active);
              if (active) { s.removeAttribute('hidden'); s.inert = false; }
              else { s.setAttribute('hidden', 'until-found'); s.inert = true; }
            });
          }
          if (typeof window.__revealAnimatedContent === 'function') {
            window.__revealAnimatedContent();
          }
          const slides = Array.from(document.querySelectorAll('.slide:not(.is-print-clone)'));
          const sl = slides[idx];
          if (sl) {
            sl.querySelectorAll('[data-anim]').forEach(el => {
              el.style.opacity = '1';
              el.style.transform = 'none';
            });
            void sl.offsetHeight;
          }
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          return Boolean(sl && sl.classList.contains('active'));
        }
        """
        return bool(self.eval_fn(fn, idx))

    def capture_png(self, clip: dict[str, float] | None = None) -> bytes:
        params: dict[str, Any] = {"format": "png"}
        if clip is not None:
            params["clip"] = clip
        res = self.call("Page.captureScreenshot", params)
        return base64.b64decode(res["data"])
