#!/usr/bin/env python3
"""
SSRF-Hardened Second-Pass Web Source Excerpt Verifier for tool-web-slide (v4.1).

Opt-in network verification utility (`V-05`): re-opens public `http/https` web sources declared in a
DeckIR JSON file and checks whether each `dataPoint.excerpt` is present (verbatim or >=0.85 figure-anchored window).

Security Hardening:
- Strictly allows only `http` and `https` schemes (blocks `file://`, `ftp://`, `data:`, etc.).
- Resolves target DNS before connecting (and across every HTTP redirect) to block loopback, link-local,
  multicast, reserved, and RFC1918/ULA private network addresses.
"""

from __future__ import annotations
import argparse
import csv
import datetime
import difflib
import html
import io
import ipaddress
import json
from pathlib import Path
import re
import socket
import sys
from typing import Any
import urllib.parse
import urllib.request

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import _cdp_host  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; WebSlideSourceVerifier/4.1)"


class UnsafeSourceUrlError(ValueError):
    """Raised when a URL violates the public HTTP/HTTPS SSRF security policy."""


def validate_public_http_url(url: str) -> str:
    """Validate that `url` uses `http`/`https` and resolves exclusively to public global IP addresses."""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise UnsafeSourceUrlError(f"Blocked non-HTTP(S) URL scheme {parsed.scheme!r} in {url!r}")
    host = (parsed.hostname or "").strip().lower()
    if not host or host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        raise UnsafeSourceUrlError(f"Blocked local/internal hostname {host!r}")

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeSourceUrlError(f"DNS resolution failed for {host!r}: {exc}") from exc

    if not infos:
        raise UnsafeSourceUrlError(f"No DNS records returned for {host!r}")

    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise UnsafeSourceUrlError(f"Blocked private/non-global IP {ip_str} resolved for {host!r}")
    return url.strip()


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        joined = urllib.parse.urljoin(req.full_url, newurl)
        validate_public_http_url(joined)
        return super().redirect_request(req, fp, code, msg, headers, joined)


def fetch_public_url(url: str, timeout: float = 15.0) -> tuple[bytes, str]:
    safe_url = validate_public_http_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    req = urllib.request.Request(safe_url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with opener.open(req, timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        return resp.read(15 * 1024 * 1024), ctype


def extract_page_text(body: bytes, ctype: str, url: str) -> str:
    clean_u = url.lower().split("?", 1)[0]
    if "pdf" in ctype or clean_u.endswith(".pdf") or body[:5] == b"%PDF-":
        try:
            import pymupdf  # type: ignore
            doc = pymupdf.open(stream=body, filetype="pdf")
            return " ".join(p.get_text() for p in doc)
        except ImportError:
            from pypdf import PdfReader  # type: ignore
            return " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(body)).pages)
    if "spreadsheet" in ctype or "excel" in ctype or clean_u.endswith((".xlsx", ".xlsm")) or body[:2] == b"PK":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(body), read_only=True, data_only=True)
        chunks: list[str] = []
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                chunks.append(" ".join("" if c is None else str(c) for c in row))
        return " ".join(chunks)
    if "csv" in ctype or clean_u.endswith(".csv"):
        rows = list(csv.reader(io.StringIO(body.decode("utf-8", errors="replace"))))
        return " ".join(" ".join(r) for r in rows)

    text = body.decode("utf-8", errors="replace")
    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return html.unescape(text)


def normalize_excerpt_text(text: str) -> str:
    out = text.replace("|", " ").replace("\u00a0", " ")
    out = out.replace("’", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", out).strip().lower()


def excerpt_matches_page(excerpt: str, page_text: str) -> bool:
    e_norm = normalize_excerpt_text(excerpt)
    p_norm = normalize_excerpt_text(page_text)
    if not e_norm or not p_norm:
        return False
    if e_norm in p_norm:
        return True
    frags = [f.strip() for f in re.split(r"\[?(?:\.\.\.|…)\]?", e_norm) if len(f.strip()) > 10]
    if len(frags) > 1 and all(f in p_norm for f in frags):
        return True
    figs = re.findall(r"\d[\d,.]*", e_norm)
    win_len = max(40, int(len(e_norm) * 1.4))
    for fig in figs[:4]:
        start = 0
        checks = 0
        while checks < 20:
            pos = p_norm.find(fig, start)
            if pos == -1:
                break
            start = pos + len(fig)
            checks += 1
            lo = max(0, pos - win_len // 2)
            hi = min(len(p_norm), pos + win_len // 2)
            window = p_norm[lo:hi]
            sm = difflib.SequenceMatcher(None, e_norm, window, autojunk=False)
            matched = sum(b.size for b in sm.get_matching_blocks())
            if matched / max(1, len(e_norm)) >= 0.85:
                return True
    return False


def verify_ir_sources(ir_path: Path, write_back: bool = False, timeout: float = 15.0) -> dict[str, Any]:
    ir = json.loads(ir_path.read_text(encoding="utf-8-sig"))
    sources = {str(s["id"]): s for s in (ir.get("sources") or []) if isinstance(s, dict) and s.get("id")}
    todo: dict[str, list[dict[str, Any]]] = {}
    for dp in ir.get("dataPoints") or []:
        if not isinstance(dp, dict):
            continue
        src = sources.get(str(dp.get("sourceId") or ""), {})
        if src.get("kind") != "web" or not src.get("url") or not dp.get("excerpt") or dp.get("estimate"):
            continue
        if (dp.get("verified") or {}).get("by") in ("verifier", "user"):
            continue
        todo.setdefault(str(src["id"]), []).append(dp)

    counts = {"match": 0, "not_found": 0, "unreachable": 0}
    today = datetime.date.today().isoformat()
    details: list[dict[str, str]] = []

    for sid, items in todo.items():
        url = str(sources[sid]["url"])
        try:
            body, ctype = fetch_public_url(url, timeout=timeout)
            page_txt: str | None = extract_page_text(body, ctype, url)
            err_msg = ""
        except UnsafeSourceUrlError:
            raise
        except Exception as exc:
            page_txt = None
            err_msg = f"{type(exc).__name__}: {str(exc)[:80]}"

        for dp in items:
            if page_txt is None:
                res = "unreachable"
            else:
                res = "match" if excerpt_matches_page(str(dp["excerpt"]), page_txt) else "not_found"
            counts[res] += 1
            details.append({"id": str(dp.get("id")), "sourceId": sid, "result": res, "error": err_msg})
            if write_back:
                ver_obj: dict[str, str] = {"result": res, "at": today, "by": "verify_sources.py"}
                if err_msg:
                    ver_obj["note"] = err_msg
                dp["verified"] = ver_obj

    if write_back and todo:
        ir_path.write_text(json.dumps(ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"counts": counts, "details": details, "written": write_back}


def main() -> None:
    _cdp_host.configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Re-fetch public HTTP(S) sources in a DeckIR file and verify verbatim excerpts (SSRF-hardened).")
    parser.add_argument("ir_file", help="Path to DeckIR .json specification file.")
    parser.add_argument("--write", action="store_true", help="Write verification results back into dataPoints[].verified.")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request HTTP timeout in seconds (default: 15).")
    args = parser.parse_args()

    target = Path(args.ir_file).resolve()
    if not target.is_file():
        print(f"[ERROR] DeckIR file not found: {target}", file=sys.stderr)
        sys.exit(1)

    res = verify_ir_sources(target, write_back=args.write, timeout=args.timeout)
    c = res["counts"]
    for item in res["details"]:
        badge = {"match": "[OK]", "not_found": "[!!]", "unreachable": "[??]"}[item["result"]]
        err_s = f" ({item['error']})" if item["error"] else ""
        print(f"  {badge} {item['id']:12s} <- {item['sourceId']:10s} : {item['result']}{err_s}")
    print(f"[VERIFY] {c['match']} match · {c['not_found']} not_found · {c['unreachable']} unreachable")
    sys.exit(1 if c["not_found"] > 0 else 0)


if __name__ == "__main__":
    main()
