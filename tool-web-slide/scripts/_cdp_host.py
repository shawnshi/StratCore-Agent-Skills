#!/usr/bin/env python3
"""
Zero-Dependency Cross-Platform Headless Chromium CDP Client for tool-web-slide (v3.3).

Eliminates `selenium` and `Pillow` dependencies on Windows/macOS/Linux by speaking RFC 6455 WebSocket +
Chrome DevTools Protocol (`Emulation.setDeviceMetricsOverride`, `Runtime.evaluate`, `Page.captureScreenshot`)
directly over Python standard library sockets. Strictly enforces C-ERR-01 (raises typed RuntimeError rather
than silently swallowing browser/probe failures).
"""

from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import queue
import re
import shutil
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

        self._sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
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

    def recv_text(self) -> str:
        fragments = bytearray()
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
                raise RuntimeError("CDP WebSocket closed by browser.")
            if opcode == 0x9:
                # Pong
                pong_mask = os.urandom(4)
                pong_hdr = bytes([0x8A, 0x80 | len(data)]) + pong_mask
                pong_body = bytes(b ^ pong_mask[i & 3] for i, b in enumerate(data))
                self._sock.sendall(pong_hdr + pong_body)
                continue
            if opcode == 0xA:
                continue
            fragments.extend(data)
            if fin:
                return fragments.decode("utf-8")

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

        self._proc = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        ws_browser_url = ""
        port = 0
        deadline = time.monotonic() + 15.0
        assert self._proc.stderr is not None
        stderr_queue: queue.Queue[str | None] = queue.Queue()

        def _pump_stderr() -> None:
            try:
                assert self._proc is not None and self._proc.stderr is not None
                for ln in self._proc.stderr:
                    stderr_queue.put(ln)
            except Exception:
                pass
            finally:
                stderr_queue.put(None)

        threading.Thread(target=_pump_stderr, daemon=True).start()
        while time.monotonic() < deadline:
            remaining = max(0.01, min(0.05, deadline - time.monotonic()))
            try:
                line = stderr_queue.get(timeout=remaining)
            except queue.Empty:
                if self._proc.poll() is not None:
                    break
                continue
            if line is None:
                break
            m = re.search(r"DevTools listening on (ws://127\.0\.0\.1:(\d+)/\S+)", line)
            if m:
                ws_browser_url = m.group(1)
                port = int(m.group(2))
                break
        if not ws_browser_url:
            self.close()
            raise RuntimeError("Timed out waiting for headless Chromium DevTools port.")

        # Fetch page target WebSocket URL
        page_ws = ""
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=3) as resp:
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
            self.close()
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

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._ws is not None:
            self._ws.close()
            self._ws = None
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=4)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            if self._proc.stderr is not None:
                try:
                    self._proc.stderr.close()
                except Exception:
                    pass
            self._proc = None
        if self._profile_dir is not None:
            try:
                self._profile_dir.cleanup()
            except Exception:
                pass
            self._profile_dir = None

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._ws is None:
            raise RuntimeError("CDP session is not open.")
        self._msg_id += 1
        req_id = self._msg_id
        self._ws.send_text(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            raw = self._ws.recv_text()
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
        uri = html_path.resolve().as_uri()
        self.call("Page.navigate", {"url": uri})
        ready_expr = (
            "document.readyState === 'complete' && "
            "(Boolean(window.__DECK_READY) || "
            "(typeof window.__DECK_READY === 'undefined' && Boolean(document.querySelector('.slide'))))"
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if self.eval_js(ready_expr):
                break
            time.sleep(0.08)

        mounted = int(self.eval_js("document.querySelectorAll('.slide:not(.is-print-clone)').length") or 0)
        if mounted == 0:
            self.call("Page.navigate", {"url": "about:blank"})
            ftree = self.call("Page.getFrameTree")
            fid = ftree["frameTree"]["frame"]["id"]
            self.call("Page.setDocumentContent", {"frameId": fid, "html": html_path.read_text(encoding="utf-8")})
            fb_deadline = time.monotonic() + 3.0
            while time.monotonic() < fb_deadline:
                if self.eval_js(ready_expr):
                    break
                time.sleep(0.08)
            mounted = int(self.eval_js("document.querySelectorAll('.slide:not(.is-print-clone)').length") or 0)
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
        stripped = fn_body.strip()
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
