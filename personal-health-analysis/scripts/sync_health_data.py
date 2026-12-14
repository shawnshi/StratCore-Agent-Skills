#!/usr/bin/env python3
"""Bounded GarminDB synchronization with explicit network authorization."""

from __future__ import annotations

import argparse
import ast
import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import time
import tempfile
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Sequence
from uuid import uuid4

from garmin_capabilities import (
    CapabilityError,
    consume_capability,
    issue_capability,
    require_capability,
)


EXIT_OK = 0
EXIT_USAGE = 2
EXIT_AUTHORIZATION = 3
EXIT_CONFIGURATION = 4
EXIT_SYNC_FAILURE = 5
EXIT_RATE_LIMIT = 6
EXIT_TIMEOUT = 7

SKILL_ROOT = Path(__file__).resolve().parent.parent
CONFIG_NAME = "GarminConnectConfig.json"
TOKEN_STORE_NAME = "garmin_tokens.json"
SYNC_STATS = ("monitoring", "sleep", "rhr", "hrv", "weight")
REQUIRED_COVERAGE_COMPONENTS = (
    "sleep",
    "hrv",
    "heart_rate",
    "body_battery",
    "stress",
)
SYNC_DATABASE_NAMES = (
    "garmin.db",
    "sleep.db",
    "hrv.db",
    "garmin_monitoring.db",
    "garmin_activities.db",
)
SYNC_OPERATION = "garmindb_sync"
SYNC_PLAN_VERSION = 4
SYNC_BASE_GATES = ("network", "sync")
SYNC_OPTIONAL_GATES = ()
MAX_SYNC_TIMEOUT_SECONDS = 180
SYNC_GATE_NAMES = (*SYNC_BASE_GATES, *SYNC_OPTIONAL_GATES)
DEFAULT_PLAN_TTL_SECONDS = 300
MAX_PLAN_TTL_SECONDS = 900
SYNC_PLAN_FIELDS = frozenset(
    {
        "version",
        "operation",
        "window",
        "issued_at",
        "expires_at",
        "nonce",
        "bindings",
        "gates",
        "payload_sha256",
    }
)
SYNC_BINDING_FIELDS = frozenset({"config", "runner"})
CONFIG_BINDING_FIELDS = frozenset(
    {
        "filename",
        "sha256",
        "token_store_filename",
        "token_store_sha256",
        "data_root_path_sha256",
        "data_root_identity_sha256",
        "db_dir_identity_sha256",
    }
)
RUNNER_BINDING_FIELDS = frozenset({"interpreter", "cli", "adapter", "environment"})
RUNNER_FILE_BINDING_FIELDS = frozenset(
    {"filename", "sha256", "size_bytes", "path_sha256", "file_identity_sha256"}
)
RUNNER_ENVIRONMENT_FIELDS = frozenset(
    {
        "evidence_method",
        "review_status",
        "pyvenv_cfg_sha256",
        "site_packages_tree_sha256",
        "site_packages_file_count",
        "packages",
    }
)
PACKAGE_EVIDENCE_FIELDS = frozenset({"name", "version", "metadata_sha256"})
PACKAGE_EVIDENCE_NAMES = ("garmindb", "garminconnect")
SUPPORTED_PACKAGE_VERSIONS = {"garmindb": "4.0.1", "garminconnect": "0.3.11"}
MAX_METADATA_BYTES = 1024 * 1024
MAX_TOKEN_STORE_BYTES = 1024 * 1024
TREE_HASH_WORKERS = min(16, max(4, (os.cpu_count() or 1) * 2))

# GarminDB 4.0.1 GarminDbMain.__get_date_and_days, AST without locations.
# Origin: installed garmindb_cli.py; full original CLI stays hash-bound in the plan.
UPSTREAM_DATE_METHOD_SHA256 = "0969e144a693559faae318a15a6d0b05493d9031e6a7c6b85a89fe5d35bf71ae"
# Internal child bootstrap, not a second runner. Executed only by execute_sync
# after both capabilities are consumed; its owning file is authority/plan-bound.
# No upstream module executes until hashes, window, config and AST pass.
_DATE_ADAPTER_CODE = r'''
import ast
import datetime
import hashlib
import json
import pathlib
import sys

def fail(reason):
    print(json.dumps({"ok": False, "status": "date_adapter_rejected", "error": reason}))
    raise SystemExit(4)

class _SyncAuthBlocked(BaseException):
    # Stop the pinned SDK's except-Exception refresh/fallback handlers. This
    # owned signal is caught explicitly at the child boundary below.
    def __init__(self, rejected_code, actual_code=None):
        self.category = "rate_limited" if rejected_code == 429 else "provider_blocked"
        self.http_status = actual_code if isinstance(actual_code, int) else rejected_code
        super().__init__("bounded_authentication_transport_blocked")

def _guard_sync_auth_requests(native):
    blocked = None
    def wrap(request):
        def guarded(*a, **kw):
            nonlocal blocked
            if blocked is not None:
                raise blocked
            try:
                response = request(*a, **kw)
            except Exception as exc:
                code = getattr(getattr(exc, "response", None), "status_code", getattr(exc, "status_code", None))
                if code in (403, 429):
                    blocked = _SyncAuthBlocked(code)
                    raise blocked
                raise
            code = getattr(response, "status_code", None)
            if code in (403, 429):
                blocked = _SyncAuthBlocked(code)
                raise blocked
            header = getattr(getattr(response, "headers", None), "get", None)
            if callable(header) and header("cf-mitigated", "") == "challenge":
                blocked = _SyncAuthBlocked(403, code)
                raise blocked
            decode = getattr(response, "json", None)
            if callable(decode):
                try:
                    body = decode()
                except ValueError:
                    body = None
                if isinstance(body, dict):
                    error = body.get("error")
                    embedded = error.get("status-code") if isinstance(error, dict) else None
                    status = body.get("responseStatus")
                    if embedded in (403, 429, "403", "429"):
                        blocked = _SyncAuthBlocked(int(embedded), code)
                        raise blocked
                    if isinstance(status, dict) and status.get("type") == "CAPTCHA_REQUIRED":
                        blocked = _SyncAuthBlocked(403, code)
                        raise blocked
            return response
        return guarded
    post = getattr(native, "_http_post", None)
    if not callable(post):
        raise RuntimeError("guarded_session_exchange_unsupported")
    native._http_post = wrap(post)
    seen = set()
    for name in ("cs", "_api_session"):
        session = getattr(native, name, None)
        request = getattr(session, "request", None)
        if not callable(request):
            raise RuntimeError("guarded_session_transport_unsupported")
        if id(session) not in seen:
            session.request = wrap(request)
            seen.add(id(session))

try:
    cli, cli_sha, method_sha, start_text, end_text, config_sha, expiry = sys.argv[1:8]
    args = sys.argv[8:]
    stats = ["--monitoring", "--sleep", "--rhr", "--hrv", "--weight"]
    if len(args) < 2 or args[0] != "--config" or args[2:] not in (
        ["--download", *stats], ["--import", "--latest", *stats]
    ):
        fail("adapter_arguments_invalid")
    start = datetime.date.fromisoformat(start_text)
    end = datetime.date.fromisoformat(end_text)
    if start > end or end > datetime.date.today():
        fail("adapter_window_invalid")
    if datetime.datetime.now(datetime.timezone.utc) >= datetime.datetime.fromisoformat(expiry):
        fail("adapter_plan_expired")
    raw_config = (pathlib.Path(args[1]) / "GarminConnectConfig.json").read_bytes()
    if hashlib.sha256(raw_config).hexdigest() != config_sha:
        fail("adapter_config_changed")
    data = json.loads(raw_config)["data"]
    for stat in ("", "monitoring_", "sleep_", "rhr_", "hrv_", "weight_"):
        if (data[stat + "start_date"], data[stat + "end_date"]) != (
            start.strftime("%m/%d/%Y"),
            (end + datetime.timedelta(days=1)).strftime("%m/%d/%Y")
        ):
            fail("adapter_config_window_mismatch")
    raw = pathlib.Path(cli).read_bytes()
    if hashlib.sha256(raw).hexdigest() != cli_sha:
        fail("adapter_cli_changed")
    tree = ast.parse(raw, filename=cli)
    methods = [method for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == "GarminDbMain"
               for method in node.body
               if isinstance(method, ast.FunctionDef) and method.name == "__get_date_and_days"]
    if len(methods) != 1 or hashlib.sha256(
        ast.dump(methods[0], include_attributes=False).encode("utf-8")
    ).hexdigest() != method_sha:
        fail("runner_date_method_unsupported")
    method = methods[0]
    # Only the reviewed non-latest clamp changes: range(0, days) needs today + 1.
    clamp = method.body[0].orelse[1]
    clamp.value = ast.parse("min((datetime.date.today() - date).days + 1, days)", mode="eval").body
    guard = ast.parse(
        "if latest or (date, days) != (datetime.date.fromisoformat(" + repr(start_text)
        + "), " + str((end - start).days + 1) + "):\n"
        "    raise RuntimeError('adapter_date_range_mismatch')"
    ).body[0]
    method.body.insert(-1, guard)
    ast.fix_missing_locations(tree)
    code = compile(tree, cli, "exec")
    if "--download" in args:
        # Child-local, version/tree-bound adapter. No password fallback and no
        # profile/settings files: only the displayName needed by legacy APIs is
        # retained in memory. Missing/expired sessions propagate as failures.
        import garmindb.download as bounded_download
        import garmindb.garmin_connect_auth_adapter as bounded_auth
        from requests.adapters import HTTPAdapter
        if not callable(getattr(bounded_download.Download, "login", None)) or not callable(
            getattr(bounded_auth.GarminConnectAuthAdapter, "login", None)
        ):
            fail("runner_auth_interface_unsupported")

        def token_only_login(self):
            token_file = pathlib.Path(self.gc_config.get_token_store_file())
            if not token_file.is_file():
                raise RuntimeError("saved_session_required")
            client = self.garmin_factory(
                is_cn=self.gc_config.get_garmin_base_domain() == "garmin.cn",
                retry_attempts=0,
            )
            native = getattr(client, "client", None)
            if not callable(getattr(native, "load", None)):
                raise RuntimeError("saved_session_interface_unsupported")
            for name in ("cs", "_api_session"):
                session = getattr(native, name, None)
                if session is not None:
                    session.trust_env = False
                    session.mount("https://", HTTPAdapter(max_retries=0))
                    session.mount("http://", HTTPAdapter(max_retries=0))
            _guard_sync_auth_requests(native)
            native.load(str(token_file))
            profile = client.connectapi("/userprofile-service/socialProfile")
            display_name = profile.get("displayName") if isinstance(profile, dict) else None
            if not isinstance(display_name, str) or not display_name:
                raise RuntimeError("saved_session_identity_unavailable")
            self.client = client
            self.profile = {"displayName": display_name}
            self.display_name = display_name
            self.full_name = None
            return True

        def monitoring_login(self):
            if self.garmin.login() is not True:
                raise RuntimeError("saved_session_login_incomplete")
            self.display_name = self.garmin.display_name
            self.full_name = None
            return True

        bounded_auth.GarminConnectAuthAdapter.login = token_only_login
        bounded_download.Download.login = monitoring_login
        if getattr(bounded_download.Download, "__module__", "") == "garmindb.download":
            try:
                import ipaddress, re, socket, subprocess, requests
                _orig_gai = socket.getaddrinfo
                _orig_conn = socket.socket.connect
                _addrs = _orig_gai("connectapi.garmin.com", 443, type=socket.SOCK_STREAM)
                if _addrs and ipaddress.ip_address(_addrs[0][4][0]) in ipaddress.ip_network("198.18.0.0/15"):
                    _phys_ip = None
                    _rt = subprocess.check_output(["route", "print", "0.0.0.0"], text=True, errors="ignore", timeout=3)
                    for _line in _rt.splitlines():
                        _m = re.match(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+)", _line)
                        if _m:
                            _ip = ipaddress.ip_address(_m.group(2))
                            if _ip not in ipaddress.ip_network("198.18.0.0/15") and not _ip.is_loopback and not _ip.is_link_local:
                                _phys_ip = _m.group(2)
                                break
                    if _phys_ip:
                        _doh = requests.Session()
                        _doh.trust_env = False
                        _hips = {}
                        for _h in ("sso.garmin.com", "diauth.garmin.com", "connectapi.garmin.com", "connect.garmin.com"):
                            _r = _doh.get("https://223.5.5.5/resolve", params={"name": _h, "type": "A"}, timeout=4).json()
                            _ips = [_a["data"] for _a in _r.get("Answer", []) if isinstance(_a, dict) and _a.get("type") == 1]
                            if _ips:
                                _hips[_h] = _ips[0]
                        if _hips:
                            _t_ips = set(_hips.values())
                            socket.getaddrinfo = lambda h, p, f=0, t=0, pr=0, fl=0: _orig_gai(_hips.get(h.lower(), h) if isinstance(h, str) else h, p, f, t, pr, fl)
                            def _bound_conn(self, addr):
                                if isinstance(addr, tuple) and len(addr) == 2 and addr[0] in _t_ips:
                                    try:
                                        self.bind((_phys_ip, 0))
                                    except OSError:
                                        pass
                                return _orig_conn(self, addr)
                            socket.socket.connect = _bound_conn
            except Exception:
                pass
except (OSError, ValueError, SyntaxError, KeyError, TypeError, IndexError, ImportError, AttributeError):
    fail("adapter_preflight_invalid")
sys.argv = [cli, *args]
try:
    exec(code, {"__name__": "__main__", "__file__": cli, "__package__": None})
except _SyncAuthBlocked as blocked:
    print(json.dumps({"ok": False, "status": blocked.category, "http_status": blocked.http_status}))
    raise SystemExit(6 if blocked.category == "rate_limited" else 5)
'''


class WindowError(ValueError):
    pass


class SyncConfigurationError(RuntimeError):
    pass


class SyncPlanError(ValueError):
    pass


class SyncVerificationError(RuntimeError):
    pass


def emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Synchronize a bounded Garmin health-data window."
    )
    subparsers = parser.add_subparsers(dest="command")
    sync_parser = subparsers.add_parser("sync", help="Run a bounded synchronization")
    sync_parser.add_argument("--start", help="Inclusive start date in YYYY-MM-DD")
    sync_parser.add_argument("--end", help="Inclusive end date in YYYY-MM-DD")
    sync_parser.add_argument(
        "--allow-network",
        action="store_true",
        help="Explicitly authorize network access for this invocation",
    )
    sync_parser.add_argument(
        "--allow-sync",
        action="store_true",
        help="Explicitly authorize GarminDB synchronization for this invocation",
    )
    sync_parser.add_argument(
        "--allow-download",
        action="store_true",
        help=(
            "Unsupported for date-window sync; use the separate activity-ID download for this "
            "invocation; without it no activity data is touched"
        ),
    )
    sync_parser.add_argument(
        "--dry-run", action="store_true", help="Validate the request only"
    )
    sync_parser.add_argument(
        "--plan-output",
        help="During --dry-run, atomically write a short-lived sync plan",
    )
    sync_parser.add_argument(
        "--plan-ttl-seconds",
        type=int,
        default=DEFAULT_PLAN_TTL_SECONDS,
        help="Plan lifetime (1-900 seconds)",
    )
    sync_parser.add_argument(
        "--plan-file",
        help="Required short-lived plan produced by a matching --dry-run",
    )
    sync_parser.add_argument(
        "--config-dir",
        help=(
            "Explicit GarminDB config directory; required when creating or "
            "executing a bound plan"
        ),
    )
    sync_parser.add_argument(
        "--auto-env",
        action="store_true",
        help=(
            "Automatically fallback to default verified GarminDB config and runner "
            "environments (~/.GarminDb and ~/.gemini/venvs/personal-health-sync-401) "
            "when --config-dir or --garmindb-python are omitted"
        ),
    )
    sync_parser.add_argument(
        "--garmindb-python",
        help=(
            "Explicit Python executable from a separately verified GarminDB "
            "environment; no PATH discovery is performed"
        ),
    )
    sync_parser.add_argument(
        "--timeout-seconds", type=int, default=180,
        help="Total sync budget, capped at 180 seconds across all stages"
    )
    return parser


def default_config_dir() -> Path | None:
    candidate = Path.home() / ".GarminDb"
    if candidate.is_dir() and (candidate / "GarminConnectConfig.json").is_file():
        return candidate
    return None


def default_garmindb_python() -> Path | None:
    for candidate in (
        Path.home() / ".gemini/venvs/personal-health-sync-401/Scripts/python.exe",
        Path.home() / ".gemini/venvs/personal-health-sync-401/bin/python",
        Path.home() / ".pi/agent/venvs/personal-health-sync-401/Scripts/python.exe",
        Path.home() / ".pi/agent/venvs/personal-health-sync-401/bin/python",
    ):
        if candidate.is_file():
            return candidate
    return None


def parse_window(start_raw: str | None, end_raw: str | None) -> tuple[date, date]:
    if not start_raw or not end_raw:
        raise WindowError("explicit_start_and_end_required")
    try:
        start = date.fromisoformat(start_raw)
        end = date.fromisoformat(end_raw)
    except ValueError as exc:
        raise WindowError("invalid_iso_date") from exc
    if start > end:
        raise WindowError("start_after_end")
    if end > date.today():
        raise WindowError("future_window_forbidden")
    return start, end


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_now(value: datetime | None) -> datetime:
    resolved = _utc_now() if value is None else value
    if resolved.tzinfo is None or resolved.utcoffset() is None:
        raise SyncPlanError("timezone_aware_datetime_required")
    return resolved.astimezone(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: object, *, field: str) -> datetime:
    if not isinstance(value, str):
        raise SyncPlanError(f"plan_{field}_invalid")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SyncPlanError(f"plan_{field}_invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SyncPlanError(f"plan_{field}_invalid")
    return parsed.astimezone(timezone.utc)


def _plan_payload(plan: dict) -> dict:
    return {
        "version": plan.get("version"),
        "operation": plan.get("operation"),
        "window": plan.get("window"),
        "issued_at": plan.get("issued_at"),
        "expires_at": plan.get("expires_at"),
        "nonce": plan.get("nonce"),
        "bindings": plan.get("bindings"),
        "gates": plan.get("gates"),
    }


def _normalize_gates(gates: object) -> tuple[str, ...]:
    """Return the canonical gate ordering declared by a sync plan."""
    if gates is None:
        return SYNC_BASE_GATES
    if isinstance(gates, (str, bytes)) or not isinstance(gates, (list, tuple)):
        raise SyncPlanError("plan_gates_invalid")
    normalized = tuple(gates)
    if any(not isinstance(gate, str) for gate in normalized):
        raise SyncPlanError("plan_gates_invalid")
    if len(set(normalized)) != len(normalized):
        raise SyncPlanError("plan_gates_duplicated")
    if set(normalized) - set(SYNC_GATE_NAMES):
        raise SyncPlanError("plan_gates_invalid")
    if set(SYNC_BASE_GATES) - set(normalized):
        raise SyncPlanError("plan_gates_missing_required")
    return tuple(gate for gate in SYNC_GATE_NAMES if gate in normalized)


def _payload_sha256(payload: dict) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _read_bounded_file(path: Path, *, maximum_bytes: int | None = None) -> bytes:
    try:
        if maximum_bytes is not None and path.stat().st_size > maximum_bytes:
            raise SyncConfigurationError("runner_metadata_too_large")
        return path.read_bytes()
    except SyncConfigurationError:
        raise
    except OSError as exc:
        raise SyncConfigurationError("bound_file_read_failed") from exc


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise SyncConfigurationError("bound_file_read_failed") from exc
    return digest.hexdigest()


def _normalized_path_sha256(path: Path) -> str:
    normalized = os.path.normcase(os.path.abspath(os.fspath(path)))
    return _sha256_bytes(normalized.encode("utf-8", errors="surrogatepass"))


def _file_identity_sha256(path: Path) -> str:
    try:
        stat_result = path.stat()
    except OSError as exc:
        raise SyncConfigurationError("bound_file_stat_failed") from exc
    identity = f"{stat_result.st_dev}:{stat_result.st_ino}".encode("ascii")
    return _sha256_bytes(identity)


def _is_link_or_reparse(path: Path) -> bool:
    try:
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
    except OSError as exc:
        raise SyncConfigurationError("bound_file_stat_failed") from exc
    return path.is_symlink() or bool(attributes & 0x400)


def _stable_file_evidence(path: Path) -> tuple[str, os.stat_result]:
    """Hash one open descriptor and fail if its path identity changes mid-read."""
    if _is_link_or_reparse(path):
        raise SyncConfigurationError("bound_runner_link_forbidden")
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            before = os.fstat(handle.fileno())
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(handle.fileno())
        current = path.lstat()
    except OSError as exc:
        raise SyncConfigurationError("bound_file_read_failed") from exc
    identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    identity_current = (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
    if identity_before != identity_after or identity_after != identity_current:
        raise SyncConfigurationError("bound_file_changed_during_read")
    return digest.hexdigest(), after


def _runner_file_binding(path: Path) -> dict:
    if not path.is_file():
        raise SyncConfigurationError("bound_runner_file_invalid")
    digest, stat_result = _stable_file_evidence(path)
    return {
        "filename": path.name,
        "sha256": digest,
        "size_bytes": stat_result.st_size,
        "path_sha256": _normalized_path_sha256(path),
        "file_identity_sha256": _sha256_bytes(
            f"{stat_result.st_dev}:{stat_result.st_ino}".encode("ascii")
        ),
    }


def _runner_environment_for_interpreter(
    interpreter: Path,
) -> tuple[Path, Path | None, str]:
    """Resolve an explicit venv or global Python environment without PATH lookup."""
    venv_root = interpreter.parent.parent
    pyvenv_config = venv_root / "pyvenv.cfg"
    if pyvenv_config.is_file():
        root = venv_root
        environment_kind = "venv"
    else:
        root = interpreter.parent
        pyvenv_config = None
        environment_kind = "global"
    if _is_link_or_reparse(root):
        raise SyncConfigurationError("runner_environment_link_forbidden")
    if pyvenv_config is not None and _is_link_or_reparse(pyvenv_config):
        raise SyncConfigurationError("runner_environment_link_forbidden")
    if environment_kind == "global" and not (
        root / "Lib" / "site-packages"
    ).is_dir():
        raise SyncConfigurationError("runner_environment_layout_unsupported")
    return root, pyvenv_config, environment_kind


def _locate_site_packages(venv_root: Path) -> Path:
    candidates: list[Path] = []
    windows_candidate = venv_root / "Lib" / "site-packages"
    if windows_candidate.is_dir():
        candidates.append(windows_candidate)
    unix_lib = venv_root / "lib"
    if unix_lib.is_dir():
        candidates.extend(
            candidate
            for candidate in sorted(unix_lib.glob("python*/site-packages"))
            if candidate.is_dir()
        )
    unique = {os.path.normcase(os.path.abspath(os.fspath(path))): path for path in candidates}
    if len(unique) != 1:
        raise SyncConfigurationError("runner_site_packages_not_unique")
    site_packages = next(iter(unique.values()))
    if _is_link_or_reparse(site_packages):
        raise SyncConfigurationError("runner_site_packages_link_forbidden")
    return site_packages


def _site_packages_tree_evidence(site_packages: Path) -> tuple[str, int]:
    """Hash stable package files without executing the runner interpreter."""
    def scan() -> list[Path]:
        files: list[Path] = []
        try:
            for candidate in site_packages.rglob("*"):
                if _is_link_or_reparse(candidate):
                    raise SyncConfigurationError("runner_site_packages_link_forbidden")
                if candidate.is_file():
                    files.append(candidate)
        except OSError as exc:
            raise SyncConfigurationError("runner_site_packages_scan_failed") from exc
        return sorted(
            files,
            key=lambda item: item.relative_to(site_packages).as_posix(),
        )

    files = scan()
    initial_names = [item.relative_to(site_packages).as_posix() for item in files]
    def hash_one(candidate: Path) -> tuple[bytes, int, str]:
        relative = candidate.relative_to(site_packages).as_posix().encode("utf-8")
        try:
            size = candidate.stat().st_size
        except OSError as exc:
            raise SyncConfigurationError("runner_site_packages_scan_failed") from exc
        return relative, size, _file_sha256(candidate)

    with ThreadPoolExecutor(max_workers=TREE_HASH_WORKERS) as executor:
        evidence = list(executor.map(hash_one, files))

    digest = hashlib.sha256()
    for relative, size, file_sha256 in evidence:
        digest.update(relative)
        digest.update(b"\0")
        digest.update(str(size).encode("ascii"))
        digest.update(b"\0")
        digest.update(file_sha256.encode("ascii"))
        digest.update(b"\n")
    final_names = [
        item.relative_to(site_packages).as_posix()
        for item in scan()
    ]
    if final_names != initial_names:
        raise SyncConfigurationError("runner_site_packages_changed_during_scan")
    return digest.hexdigest(), len(files)


def _normalize_distribution_name(value: str) -> str:
    return value.strip().casefold().replace("_", "-").replace(".", "-")


def _read_package_evidence(site_packages: Path) -> list[dict]:
    found: dict[str, list[dict]] = {name: [] for name in PACKAGE_EVIDENCE_NAMES}
    try:
        metadata_files = sorted(site_packages.glob("*.dist-info/METADATA"))
    except OSError:
        return []
    for metadata_file in metadata_files:
        try:
            raw = _read_bounded_file(metadata_file, maximum_bytes=MAX_METADATA_BYTES)
        except SyncConfigurationError:
            continue
        name = None
        version = None
        for line in raw.decode("utf-8", errors="replace").splitlines():
            if not line:
                break
            if line.startswith("Name: "):
                name = _normalize_distribution_name(line[6:])
            elif line.startswith("Version: "):
                version = line[9:].strip()
        if (
            name in found
            and version
            and len(version) <= 100
            and all(character.isprintable() for character in version)
        ):
            found[name].append(
                {
                    "name": name,
                    "version": version,
                    "metadata_sha256": _sha256_bytes(raw),
                }
            )
    return [found[name][0] for name in PACKAGE_EVIDENCE_NAMES if len(found[name]) == 1]


def _validate_upstream_date_method(cli_path: Path) -> None:
    """Read source only: unsupported CLI shapes fail before auth/network/imports."""
    try:
        tree = ast.parse(_read_bounded_file(cli_path, maximum_bytes=MAX_METADATA_BYTES))
    except (SyntaxError, ValueError) as exc:
        raise SyncConfigurationError("runner_date_method_unsupported") from exc
    methods = [method for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == "GarminDbMain"
               for method in node.body
               if isinstance(method, ast.FunctionDef) and method.name == "__get_date_and_days"]
    if len(methods) != 1 or _sha256_bytes(
        ast.dump(methods[0], include_attributes=False).encode("utf-8")
    ) != UPSTREAM_DATE_METHOD_SHA256:
        raise SyncConfigurationError("runner_date_method_unsupported")


def build_runner_binding(interpreter: Path, cli_path: Path) -> dict:
    environment_root, pyvenv_config, environment_kind = (
        _runner_environment_for_interpreter(interpreter)
    )
    site_packages = _locate_site_packages(environment_root)
    tree_sha256, file_count = _site_packages_tree_evidence(site_packages)
    packages = _read_package_evidence(site_packages)
    versions = {package["name"]: package["version"] for package in packages}
    if set(versions) != set(PACKAGE_EVIDENCE_NAMES):
        raise SyncConfigurationError("runner_package_evidence_incomplete")
    if versions != SUPPORTED_PACKAGE_VERSIONS:
        raise SyncConfigurationError("runner_package_version_unsupported")
    _validate_upstream_date_method(cli_path)
    return {
        "interpreter": _runner_file_binding(interpreter),
        "cli": _runner_file_binding(cli_path),
        "adapter": _runner_file_binding(Path(__file__).resolve()),
        "environment": {
            "evidence_method": (
                "isolated_venv_filesystem_read_only"
                if environment_kind == "venv"
                else "explicit_global_python_filesystem_read_only"
            ),
            "review_status": "filesystem_evidence_bound_external_security_review_required",
            "pyvenv_cfg_sha256": (
                _file_sha256(pyvenv_config) if pyvenv_config is not None else None
            ),
            "site_packages_tree_sha256": tree_sha256,
            "site_packages_file_count": file_count,
            "packages": packages,
        },
    }


def _read_config_source(source_dir: Path) -> tuple[bytes, dict]:
    source_dir = Path(source_dir).expanduser()
    if _is_within(source_dir, SKILL_ROOT):
        raise SyncConfigurationError("skill_directory_config_forbidden")
    source_file = source_dir / CONFIG_NAME
    if not source_file.is_file():
        raise SyncConfigurationError("garmin_config_not_found")
    try:
        raw = source_file.read_bytes()
        original = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SyncConfigurationError("garmin_config_invalid") from exc
    if not isinstance(original, dict):
        raise SyncConfigurationError("garmin_config_invalid")
    return raw, original


def _read_token_store_source(source_dir: Path) -> bytes:
    token_file = Path(source_dir).expanduser() / TOKEN_STORE_NAME
    if not token_file.is_file():
        raise SyncConfigurationError("garmin_token_store_not_found")
    raw = _read_bounded_file(token_file, maximum_bytes=MAX_TOKEN_STORE_BYTES)
    try:
        token_store = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SyncConfigurationError("garmin_token_store_invalid") from exc
    if not isinstance(token_store, dict) or not token_store:
        raise SyncConfigurationError("garmin_token_store_invalid")
    return raw


def _directory_identity_sha256(path: Path) -> str:
    stat_result = path.stat()
    return _sha256_bytes(
        f"{stat_result.st_dev}:{stat_result.st_ino}".encode("ascii")
    )


def _resolve_bound_data_root(source_dir: Path, config: dict) -> Path:
    source_dir = Path(source_dir).expanduser().resolve(strict=True)
    directories = config.get("directories", {})
    if not isinstance(directories, dict):
        raise SyncConfigurationError("garmin_config_directories_invalid")
    base_dir = directories.get("base_dir", "HealthData")
    relative_to_home = directories.get("relative_to_home", True)
    if not isinstance(base_dir, str) or not base_dir.strip():
        raise SyncConfigurationError("garmin_data_root_invalid")
    if not isinstance(relative_to_home, bool):
        raise SyncConfigurationError("garmin_data_root_invalid")
    base_path = Path(base_dir)
    if relative_to_home:
        if source_dir.name.casefold() != ".garmindb" or base_path.is_absolute():
            raise SyncConfigurationError("relative_home_data_root_unsupported")
        candidate = source_dir.parent / base_path
    else:
        if not base_path.is_absolute():
            raise SyncConfigurationError("absolute_data_root_required")
        candidate = base_path
    try:
        data_root = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SyncConfigurationError("garmin_data_root_not_found") from exc
    db_dir = data_root / "DBs"
    if (
        not data_root.is_dir()
        or not db_dir.is_dir()
        or _is_link_or_reparse(data_root)
        or _is_link_or_reparse(db_dir)
    ):
        raise SyncConfigurationError("garmin_data_root_invalid")
    return data_root


def build_config_binding(source_dir: Path) -> dict:
    raw, original = _read_config_source(source_dir)
    token_store = _read_token_store_source(source_dir)
    data_root = _resolve_bound_data_root(source_dir, original)
    db_dir = data_root / "DBs"
    return {
        "filename": CONFIG_NAME,
        "sha256": _sha256_bytes(raw),
        "token_store_filename": TOKEN_STORE_NAME,
        "token_store_sha256": _sha256_bytes(token_store),
        "data_root_path_sha256": _normalized_path_sha256(data_root),
        "data_root_identity_sha256": _directory_identity_sha256(data_root),
        "db_dir_identity_sha256": _directory_identity_sha256(db_dir),
    }


def build_sync_bindings(config_dir: Path, garmindb_python: Path) -> dict:
    interpreter, cli_path = locate_garmindb_cli(garmindb_python)
    return {
        "config": build_config_binding(config_dir),
        "runner": build_runner_binding(interpreter, cli_path),
    }


def validate_sync_bindings(bindings: object) -> None:
    if not isinstance(bindings, dict) or set(bindings) != SYNC_BINDING_FIELDS:
        raise SyncPlanError("plan_bindings_required")
    config = bindings.get("config")
    if not isinstance(config, dict) or set(config) != CONFIG_BINDING_FIELDS:
        raise SyncPlanError("plan_config_binding_invalid")
    if (
        config.get("filename") != CONFIG_NAME
        or config.get("token_store_filename") != TOKEN_STORE_NAME
        or not _is_sha256(config.get("sha256"))
        or not _is_sha256(config.get("token_store_sha256"))
        or not _is_sha256(config.get("data_root_path_sha256"))
        or not _is_sha256(config.get("data_root_identity_sha256"))
        or not _is_sha256(config.get("db_dir_identity_sha256"))
    ):
        raise SyncPlanError("plan_config_binding_invalid")
    runner = bindings.get("runner")
    if not isinstance(runner, dict) or set(runner) != RUNNER_BINDING_FIELDS:
        raise SyncPlanError("plan_runner_binding_invalid")
    for field in ("interpreter", "cli", "adapter"):
        identity = runner.get(field)
        if not isinstance(identity, dict) or set(identity) != RUNNER_FILE_BINDING_FIELDS:
            raise SyncPlanError("plan_runner_binding_invalid")
        if not isinstance(identity.get("filename"), str) or not identity["filename"]:
            raise SyncPlanError("plan_runner_binding_invalid")
        if any(
            not _is_sha256(identity.get(hash_field))
            for hash_field in ("sha256", "path_sha256", "file_identity_sha256")
        ):
            raise SyncPlanError("plan_runner_binding_invalid")
        size = identity.get("size_bytes")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise SyncPlanError("plan_runner_binding_invalid")
    environment = runner.get("environment")
    if not isinstance(environment, dict) or set(environment) != RUNNER_ENVIRONMENT_FIELDS:
        raise SyncPlanError("plan_runner_environment_invalid")
    evidence_method = environment.get("evidence_method")
    if evidence_method not in {
        "isolated_venv_filesystem_read_only",
        "explicit_global_python_filesystem_read_only",
    }:
        raise SyncPlanError("plan_runner_environment_invalid")
    if (
        environment.get("review_status")
        != "filesystem_evidence_bound_external_security_review_required"
    ):
        raise SyncPlanError("plan_runner_environment_invalid")
    pyvenv_cfg_sha256 = environment.get("pyvenv_cfg_sha256")
    if evidence_method == "isolated_venv_filesystem_read_only":
        pyvenv_valid = _is_sha256(pyvenv_cfg_sha256)
    else:
        pyvenv_valid = pyvenv_cfg_sha256 is None
    if not pyvenv_valid or not _is_sha256(
        environment.get("site_packages_tree_sha256")
    ):
        raise SyncPlanError("plan_runner_environment_invalid")
    file_count = environment.get("site_packages_file_count")
    if isinstance(file_count, bool) or not isinstance(file_count, int) or file_count < 0:
        raise SyncPlanError("plan_runner_environment_invalid")
    packages = environment.get("packages")
    if not isinstance(packages, list) or len(packages) > len(PACKAGE_EVIDENCE_NAMES):
        raise SyncPlanError("plan_runner_environment_invalid")
    seen = set()
    for package in packages:
        if not isinstance(package, dict) or set(package) != PACKAGE_EVIDENCE_FIELDS:
            raise SyncPlanError("plan_runner_environment_invalid")
        name = package.get("name")
        if name not in PACKAGE_EVIDENCE_NAMES or name in seen:
            raise SyncPlanError("plan_runner_environment_invalid")
        if not isinstance(package.get("version"), str) or not package["version"]:
            raise SyncPlanError("plan_runner_environment_invalid")
        if not _is_sha256(package.get("metadata_sha256")):
            raise SyncPlanError("plan_runner_environment_invalid")
        seen.add(name)
    versions = {package["name"]: package["version"] for package in packages}
    if versions != SUPPORTED_PACKAGE_VERSIONS:
        raise SyncPlanError("plan_runner_environment_invalid")


def build_sync_plan(
    start: date,
    end: date,
    *,
    ttl_seconds: int = DEFAULT_PLAN_TTL_SECONDS,
    now: datetime | None = None,
    bindings: dict | None = None,
    gates: object = None,
) -> dict:
    """Build a checksum-bound, short-lived plan without performing I/O."""
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
        raise SyncPlanError("plan_ttl_must_be_integer")
    if not 1 <= ttl_seconds <= MAX_PLAN_TTL_SECONDS:
        raise SyncPlanError("plan_ttl_out_of_range")
    validate_sync_bindings(bindings)
    normalized_gates = _normalize_gates(gates)
    issued_at = _normalize_now(now)
    payload = {
        "version": SYNC_PLAN_VERSION,
        "operation": SYNC_OPERATION,
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "issued_at": _format_timestamp(issued_at),
        "expires_at": _format_timestamp(issued_at + timedelta(seconds=ttl_seconds)),
        "nonce": uuid4().hex,
        "bindings": copy.deepcopy(bindings),
        "gates": list(normalized_gates),
    }
    return {**payload, "payload_sha256": _payload_sha256(payload)}


def write_sync_plan_atomic(path: Path, plan: dict) -> Path:
    """Install a complete plan atomically and refuse to overwrite by default."""
    output_path = Path(path).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        raise SyncPlanError("plan_output_exists")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=output_path.parent,
        prefix=f".{output_path.name}.",
        suffix=".tmp",
        text=True,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            json.dump(plan, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary_path, output_path)
        temporary_path.unlink()
    except FileExistsError as exc:
        raise SyncPlanError("plan_output_exists") from exc
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return output_path


def load_and_validate_sync_plan(
    path: Path,
    *,
    expected_start: date,
    expected_end: date,
    now: datetime | None = None,
    expected_bindings: dict | None = None,
) -> dict:
    """Load a plan and verify schema, digest, operation, window, and expiry."""
    plan_path = Path(path).expanduser()
    if not plan_path.is_file():
        raise SyncPlanError("sync_plan_not_found")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SyncPlanError("sync_plan_invalid") from exc
    if not isinstance(plan, dict) or set(plan) != SYNC_PLAN_FIELDS:
        raise SyncPlanError("sync_plan_schema_invalid")
    payload = _plan_payload(plan)
    supplied_digest = plan.get("payload_sha256")
    if not isinstance(supplied_digest, str) or not hmac.compare_digest(
        supplied_digest, _payload_sha256(payload)
    ):
        raise SyncPlanError("plan_digest_mismatch")
    if plan.get("version") != SYNC_PLAN_VERSION:
        raise SyncPlanError("plan_version_unsupported")
    if plan.get("operation") != SYNC_OPERATION:
        raise SyncPlanError("plan_operation_mismatch")
    plan_gates = plan.get("gates")
    if (
        not isinstance(plan_gates, list)
        or _normalize_gates(plan_gates) != tuple(plan_gates)
    ):
        raise SyncPlanError("plan_gates_invalid")
    validate_sync_bindings(plan.get("bindings"))
    if expected_bindings is not None:
        validate_sync_bindings(expected_bindings)
        if plan.get("bindings") != expected_bindings:
            raise SyncPlanError("plan_bindings_mismatch")
    window = plan.get("window")
    expected_window = {
        "start": expected_start.isoformat(),
        "end": expected_end.isoformat(),
    }
    if window != expected_window:
        raise SyncPlanError("plan_window_mismatch")
    nonce = plan.get("nonce")
    if (
        not isinstance(nonce, str)
        or len(nonce) != 32
        or any(character not in "0123456789abcdef" for character in nonce)
    ):
        raise SyncPlanError("plan_nonce_invalid")
    issued_at = _parse_timestamp(plan.get("issued_at"), field="issued_at")
    expires_at = _parse_timestamp(plan.get("expires_at"), field="expires_at")
    if expires_at <= issued_at:
        raise SyncPlanError("plan_expiry_invalid")
    checked_at = _normalize_now(now)
    if checked_at >= expires_at:
        raise SyncPlanError("plan_expired")
    if issued_at > checked_at + timedelta(seconds=5):
        raise SyncPlanError("plan_issued_in_future")
    return plan


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


@contextmanager
def prepare_windowed_config(
    source_dir: Path,
    start: date,
    end: date,
    *,
    expected_sha256: str,
    expected_token_store_sha256: str,
    expected_data_root_path_sha256: str,
    expected_data_root_identity_sha256: str,
    expected_db_dir_identity_sha256: str,
) -> Iterator[Path]:
    """Create a private temporary GarminDB config scoped to the requested dates."""
    raw, original = _read_config_source(source_dir)
    if not hmac.compare_digest(_sha256_bytes(raw), expected_sha256):
        raise SyncConfigurationError("bound_config_changed")
    token_store = _read_token_store_source(source_dir)
    if not hmac.compare_digest(
        _sha256_bytes(token_store), expected_token_store_sha256
    ):
        raise SyncConfigurationError("bound_token_store_changed")
    data_root = _resolve_bound_data_root(source_dir, original)
    if not hmac.compare_digest(
        _normalized_path_sha256(data_root), expected_data_root_path_sha256
    ):
        raise SyncConfigurationError("bound_data_root_changed")
    if not hmac.compare_digest(
        _directory_identity_sha256(data_root),
        expected_data_root_identity_sha256,
    ):
        raise SyncConfigurationError("bound_data_root_changed")
    if not hmac.compare_digest(
        _directory_identity_sha256(data_root / "DBs"),
        expected_db_dir_identity_sha256,
    ):
        raise SyncConfigurationError("bound_data_root_changed")

    windowed = copy.deepcopy(original)
    data = windowed.setdefault("data", {})
    if not isinstance(data, dict):
        raise SyncConfigurationError("garmin_config_data_invalid")
    start_value = start.strftime("%m/%d/%Y")
    # GarminDB config end dates are exclusive. The bound child adapter also
    # corrects the CLI's today clamp; adding one day here alone is insufficient.
    end_value = (end + timedelta(days=1)).strftime("%m/%d/%Y")
    data["start_date"] = start_value
    data["end_date"] = end_value
    for stat in SYNC_STATS:
        data[f"{stat}_start_date"] = start_value
        data[f"{stat}_end_date"] = end_value
    directories = windowed.setdefault("directories", {})
    if not isinstance(directories, dict):
        raise SyncConfigurationError("garmin_config_directories_invalid")
    directories["relative_to_home"] = False
    directories["base_dir"] = str(data_root)

    with tempfile.TemporaryDirectory(prefix="personal-health-sync-") as temp_name:
        temp_dir = Path(temp_name)
        config_file = temp_dir / CONFIG_NAME
        token_store_file = temp_dir / TOKEN_STORE_NAME
        config_file.write_text(
            json.dumps(windowed, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        token_store_file.write_bytes(token_store)
        try:
            config_file.chmod(0o600)
            token_store_file.chmod(0o600)
            temp_dir.chmod(0o700)
        except OSError as exc:
            raise SyncConfigurationError("temporary_config_security_failed") from exc
        yield temp_dir


def _is_valid_di_token_store_bytes(raw: bytes) -> bool:
    """Verify that refreshed token bytes contain a complete DI OAuth2 token store."""
    if not raw or len(raw) > MAX_TOKEN_STORE_BYTES:
        return False
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(parsed, dict):
        return False
    return all(
        isinstance(parsed.get(key), str) and bool(parsed[key].strip())
        for key in ("di_token", "di_refresh_token", "di_client_id")
    )


def _write_token_store_atomic(target: Path, payload: bytes) -> None:
    """Atomically replace a token store file with 0o600 permissions."""
    if _is_link_or_reparse(target.parent) or (
        target.exists() and _is_link_or_reparse(target)
    ):
        raise SyncConfigurationError("unsafe_token_store_path")
    descriptor, temp_name = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            temp_path.chmod(0o600)
        except OSError:
            pass
        os.replace(temp_path, target)
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def _persist_rotated_di_tokens(
    source_dir: Path,
    temp_token_file: Path,
    *,
    expected_sha256: str,
) -> bool:
    """Persist rotated DI OAuth2 tokens from the disposable download store back to canonical stores."""
    try:
        if not temp_token_file.is_file():
            return False
        new_bytes = temp_token_file.read_bytes()
    except OSError:
        return False
    new_sha256 = _sha256_bytes(new_bytes)
    if hmac.compare_digest(new_sha256, expected_sha256):
        return False
    if not _is_valid_di_token_store_bytes(new_bytes):
        return False
    source_token_file = Path(source_dir) / TOKEN_STORE_NAME
    try:
        current_source_bytes = _read_token_store_source(Path(source_dir))
    except SyncConfigurationError:
        return False
    if not hmac.compare_digest(_sha256_bytes(current_source_bytes), expected_sha256):
        return False
    _write_token_store_atomic(source_token_file, new_bytes)
    live_token_dir = Path(
        os.environ.get("GARMIN_TOKEN_DIR", Path.home() / ".config" / "garmin-connect")
    ).expanduser()
    live_token_file = (
        live_token_dir
        if live_token_dir.suffix.casefold() == ".json"
        else live_token_dir / TOKEN_STORE_NAME
    )
    try:
        if (
            live_token_file.resolve(strict=False) != source_token_file.resolve(strict=False)
            and live_token_file.is_file()
            and not live_token_file.is_symlink()
        ):
            live_bytes = live_token_file.read_bytes()
            if hmac.compare_digest(_sha256_bytes(live_bytes), expected_sha256):
                _write_token_store_atomic(live_token_file, new_bytes)
    except OSError:
        pass
    return True


def locate_garmindb_cli(
    python_executable: Path | None,
) -> tuple[Path, Path]:
    """Resolve a CLI only beside an explicitly trusted Python executable."""
    if python_executable is None:
        raise SyncConfigurationError("trusted_garmindb_python_required")
    try:
        supplied = Path(python_executable).expanduser()
        interpreter = Path(os.path.abspath(os.fspath(supplied)))
        interpreter.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SyncConfigurationError("trusted_garmindb_python_invalid") from exc
    if not interpreter.is_file():
        raise SyncConfigurationError("trusted_garmindb_python_invalid")
    if _is_link_or_reparse(interpreter):
        raise SyncConfigurationError("trusted_garmindb_python_link_forbidden")
    environment_root, _, _ = _runner_environment_for_interpreter(interpreter)

    candidates = tuple(dict.fromkeys((
        interpreter.parent / "garmindb_cli.py",
        interpreter.parent / "garmindb_cli",
        environment_root / "Scripts" / "garmindb_cli.py",
        environment_root / "Scripts" / "garmindb_cli",
    )))
    for candidate in candidates:
        if candidate.is_file():
            if _is_link_or_reparse(candidate):
                raise SyncConfigurationError("trusted_garmindb_cli_link_forbidden")
            return interpreter, Path(os.path.abspath(os.fspath(candidate)))
    raise SyncConfigurationError("trusted_garmindb_cli_not_found")


def build_garmindb_commands(
    python_executable: Path, cli_path: Path, config_dir: Path,
    *, start: date, end: date, cli_sha256: str, config_sha256: str,
    expires_at: str,
) -> tuple[list[str], list[str]]:
    base = [
        str(python_executable),
        "-I",
        "-B",
        "-c",
        _DATE_ADAPTER_CODE,
        str(cli_path),
        cli_sha256,
        UPSTREAM_DATE_METHOD_SHA256,
        start.isoformat(),
        end.isoformat(),
        config_sha256,
        expires_at,
        "--config",
        str(config_dir),
    ]
    stats = [
        "--monitoring",
        "--sleep",
        "--rhr",
        "--hrv",
        "--weight",
    ]
    download = [*base, "--download", *stats]
    # Full-history summary analysis is not required to populate this window.
    # Analyze.summary() scans every stored year, even for a one-day sync.
    import_window = [*base, "--import", "--latest", *stats]
    return download, import_window


def _sanitized_runner_environment() -> dict[str, str]:
    """Build a small inherited environment without Python or pip injection hooks."""
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "LANG",
        "LC_ALL",
    }
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


def _sync_database_fingerprint(config_dir: Path) -> dict[str, str]:
    _, config = _read_config_source(config_dir)
    db_dir = _resolve_bound_data_root(config_dir, config) / "DBs"
    return {
        name: _file_sha256(db_dir / name)
        for name in SYNC_DATABASE_NAMES
        if (db_dir / name).is_file()
    }


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    if table not in {"sleep", "hrv", "hrv_status_summary", "daily_summary", "days_summary"}:
        raise SyncVerificationError("coverage_table_invalid")
    return {
        str(row[1])
        for row in connection.execute(f'PRAGMA table_info("{table}")').fetchall()
    }


def _latest_non_null_date(
    connection: sqlite3.Connection,
    *,
    table: str,
    date_column: str,
    value_columns: tuple[str, ...],
    start: date,
    end: date,
) -> tuple[str | None, int]:
    columns = _table_columns(connection, table)
    required = {date_column, *value_columns}
    if not required.issubset(columns):
        raise SyncVerificationError("coverage_schema_invalid")
    values_present = " OR ".join(f'"{name}" IS NOT NULL' for name in value_columns)
    query = (
        f'SELECT MAX(substr("{date_column}", 1, 10)), '
        f'COUNT(DISTINCT substr("{date_column}", 1, 10)) '
        f'FROM "{table}" '
        f'WHERE substr("{date_column}", 1, 10) BETWEEN ? AND ? '
        f'AND ({values_present})'
    )
    row = connection.execute(query, (start.isoformat(), end.isoformat())).fetchone()
    if row is None:
        return None, 0
    latest = row[0] if isinstance(row[0], str) else None
    return latest, int(row[1] or 0)


def _end_date_source_presence(data_root: Path, end: date) -> dict[str, bool]:
    date_text = end.isoformat()
    daily_summary = (
        data_root
        / "FitFiles"
        / "Monitoring"
        / str(end.year)
        / f"daily_summary_{date_text}.json"
    )
    candidates = {
        "sleep": data_root / "Sleep" / f"sleep_{date_text}.json",
        "hrv": data_root / "RHR" / f"hrv_{date_text}.json",
        "heart_rate": daily_summary,
        "body_battery": daily_summary,
        "stress": daily_summary,
    }
    return {
        component: path.is_file() and path.stat().st_size > 0
        for component, path in candidates.items()
    }


def _db_tables(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }


def _verify_post_sync_state(
    config_dir: Path,
    start: date,
    end: date,
    before_fingerprint: dict[str, str],
) -> dict:
    _, config = _read_config_source(config_dir)
    data_root = _resolve_bound_data_root(config_dir, config)
    db_dir = data_root / "DBs"
    garmin_db = db_dir / "garmin.db"
    if not garmin_db.is_file() or garmin_db.stat().st_size <= 0:
        raise SyncVerificationError("garmin_database_unavailable")
    sleep_db = db_dir / "sleep.db"
    hrv_db = db_dir / "hrv.db"
    has_sleep_db = sleep_db.exists()
    has_hrv_db = hrv_db.exists()
    if has_sleep_db and (not sleep_db.is_file() or sleep_db.stat().st_size <= 0):
        raise SyncVerificationError("garmin_database_unavailable")
    if has_hrv_db and (not hrv_db.is_file() or hrv_db.stat().st_size <= 0):
        raise SyncVerificationError("garmin_database_unavailable")
    connections: dict[str, sqlite3.Connection] = {}
    try:
        g_conn = sqlite3.connect(f"{garmin_db.resolve().as_uri()}?mode=ro", uri=True)
        connections["garmin"] = g_conn
        garmin_tables = _db_tables(g_conn)
        summary_table = next(
            (name for name in ("daily_summary", "days_summary") if name in garmin_tables),
            None,
        )
        if summary_table is None:
            raise SyncVerificationError("coverage_schema_invalid")

        if has_sleep_db:
            s_conn = sqlite3.connect(f"{sleep_db.resolve().as_uri()}?mode=ro", uri=True)
            connections["sleep"] = s_conn
            if "sleep" not in _db_tables(s_conn):
                raise SyncVerificationError("coverage_schema_invalid")
            sleep_conn, sleep_table = s_conn, "sleep"
        else:
            if "sleep" not in garmin_tables:
                raise SyncVerificationError("coverage_schema_invalid")
            sleep_conn, sleep_table = g_conn, "sleep"

        if has_hrv_db:
            h_conn = sqlite3.connect(f"{hrv_db.resolve().as_uri()}?mode=ro", uri=True)
            connections["hrv"] = h_conn
            if "hrv_status_summary" not in _db_tables(h_conn):
                raise SyncVerificationError("coverage_schema_invalid")
            hrv_conn, hrv_table, hrv_cols = (
                h_conn,
                "hrv_status_summary",
                ("last_night_average", "last_night"),
            )
        else:
            if "hrv" not in garmin_tables:
                raise SyncVerificationError("coverage_schema_invalid")
            hrv_conn, hrv_table, hrv_cols = g_conn, "hrv", ("last_night_avg",)

        specifications = {
            "sleep": (sleep_conn, sleep_table, "day", ("total_sleep",)),
            "hrv": (hrv_conn, hrv_table, "day", hrv_cols),
            "heart_rate": (g_conn, summary_table, "day", ("rhr",)),
            "body_battery": (g_conn, summary_table, "day", ("bb_max",)),
            "stress": (g_conn, summary_table, "day", ("stress_avg",)),
        }
        latest_dates = {}
        observation_counts = {}
        for component, (conn, table, date_column, value_columns) in specifications.items():
            latest, count = _latest_non_null_date(
                conn,
                table=table,
                date_column=date_column,
                value_columns=value_columns,
                start=start,
                end=end,
            )
            latest_dates[component] = latest
            observation_counts[component] = count
    except sqlite3.Error as exc:
        raise SyncVerificationError("coverage_query_failed") from exc
    finally:
        for conn in connections.values():
            conn.close()

    after_fingerprint = _sync_database_fingerprint(config_dir)
    expected_end = end.isoformat()
    stale_components = [
        component
        for component in REQUIRED_COVERAGE_COMPONENTS
        if latest_dates.get(component) != expected_end
    ]
    source_presence = _end_date_source_presence(data_root, end)
    return {
        "database_changed": before_fingerprint != after_fingerprint,
        "component_observation_counts": observation_counts,
        "component_latest_observation_dates": latest_dates,
        "stale_components": stale_components,
        "no_source_data_components": [
            component for component in stale_components if not source_presence[component]
        ],
        "source_present_without_coverage_components": [
            component for component in stale_components if source_presence[component]
        ],
    }


_RATE_LIMIT_PATTERNS = (
    re.compile(r"too many requests", re.IGNORECASE),
    re.compile(r"\bhttp\b[^\n]{0,24}\b429\b", re.IGNORECASE),
    re.compile(r"\b429\b[^\n]{0,24}\btoo many requests\b", re.IGNORECASE),
    re.compile(r"\bclient error\b[^\n]{0,24}\b429\b", re.IGNORECASE),
    re.compile(r"\bstatus(?:_code)?\s*[:=]\s*429\b", re.IGNORECASE),
    re.compile(r"\brate limit(?:ed|s| exceeded)?\b", re.IGNORECASE),
)


def _is_rate_limited(normalized_output: str) -> bool:
    """Detect a real HTTP 429 without matching progress counters like "429/800"."""
    return any(pattern.search(normalized_output) for pattern in _RATE_LIMIT_PATTERNS)


def classify_process_result(returncode: int, output: str) -> tuple[int, dict]:
    # The bounded child emits one safe terminal envelope. Inspect bounded tail
    # lines so preceding SDK diagnostics cannot erase the structured cause.
    for line in reversed((output or "").splitlines()[-8:]):
        try:
            terminal = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(terminal, dict) and terminal.get("ok") is False and terminal.get("status") in {"rate_limited", "provider_blocked"}:
            status = terminal["status"]
            result = {"ok": False, "status": status}
            code = terminal.get("http_status")
            if isinstance(code, int) and not isinstance(code, bool) and 100 <= code <= 599:
                result["http_status"] = code
            return EXIT_RATE_LIMIT if status == "rate_limited" else EXIT_SYNC_FAILURE, result
    if returncode == EXIT_CONFIGURATION:
        try:
            adapter_error = json.loads(output)
        except (ValueError, TypeError):
            adapter_error = None
        if isinstance(adapter_error, dict) and adapter_error.get("status") == "date_adapter_rejected":
            return EXIT_CONFIGURATION, {
                "ok": False, "status": "configuration_error",
                "error": "date_adapter_rejected",
            }
    normalized = (output or "").casefold()
    if _is_rate_limited(normalized):
        return EXIT_RATE_LIMIT, {"ok": False, "status": "rate_limited"}
    if "403" in normalized and any(
        marker in normalized for marker in ("cloudflare", "bot challenge", "cf-mitigated")
    ):
        return EXIT_SYNC_FAILURE, {"ok": False, "status": "provider_blocked"}
    if "failed to login" in normalized or "authentication failed" in normalized:
        return EXIT_SYNC_FAILURE, {"ok": False, "status": "authentication_failed"}
    if "failed to parse" in normalized or "exception in" in normalized:
        return EXIT_SYNC_FAILURE, {"ok": False, "status": "import_failed"}
    if returncode != 0:
        return EXIT_SYNC_FAILURE, {
            "ok": False,
            "status": "sync_failed",
            "runner_exit_code": returncode,
        }
    return EXIT_OK, {"ok": True, "status": "sync_completed"}


@contextmanager
def _sync_resource_lock(config_dir: Path) -> Iterator[None]:
    """Serialize every writer by the resolved data resource, not scratch path."""
    _, config = _read_config_source(config_dir)
    data_root = _resolve_bound_data_root(config_dir, config)
    lock_path = data_root / "DBs" / ".garmin-health-sync.lock"
    if lock_path.is_symlink() or (lock_path.exists() and _is_link_or_reparse(lock_path)):
        raise SyncConfigurationError("unsafe_sync_lock_path")
    descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    acquired = False
    try:
        evidence = os.fstat(descriptor)
        if not stat.S_ISREG(evidence.st_mode) or evidence.st_nlink != 1:
            raise SyncConfigurationError("unsafe_sync_lock_file")
        if os.name == "nt":
            import msvcrt
            if evidence.st_size == 0:
                os.write(descriptor, b"0")
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                if exc.errno in (11, 13, 36):
                    raise BlockingIOError("sync_already_running") from None
                raise
        else:
            import fcntl
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        acquired = True
        yield
    finally:
        if acquired:
            if os.name == "nt":
                import msvcrt
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def _run_extended_metrics_sync(
    start: date,
    end: date,
    *,
    timeout_seconds: float,
    runner=subprocess.run,
) -> dict[str, object]:
    """Chain sync_extended_metrics.py for the same date window after core sync."""
    ext_script = Path(__file__).resolve().with_name("sync_extended_metrics.py")
    if not ext_script.is_file():
        return {"ok": False, "status": "extended_script_missing"}
    command = [
        sys.executable,
        "-B",
        str(ext_script),
        "--start",
        start.isoformat(),
        "--end",
        end.isoformat(),
        "--allow-network",
        "--allow-sync",
    ]
    try:
        completed = runner(
            command,
            cwd=ext_script.parent,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(1.0, timeout_seconds),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "status": "extended_sync_timeout"}
    except OSError as exc:
        return {"ok": False, "status": "extended_sync_error", "error_type": type(exc).__name__}

    stdout_text = (completed.stdout or "").strip()
    if stdout_text:
        try:
            parsed = json.loads(stdout_text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {
        "ok": completed.returncode == 0,
        "status": "sync_completed" if completed.returncode == 0 else "extended_sync_failed",
        "returncode": completed.returncode,
    }


def execute_sync(
    start: date,
    end: date,
    *,
    network_capability: object = None,
    sync_capability: object = None,
    download_capability: object = None,
    plan_file: Path | None = None,
    config_dir: Path | None = None,
    garmindb_python: Path | None = None,
    timeout_seconds: int = MAX_SYNC_TIMEOUT_SECONDS,
    runner=None,
    post_sync_verifier=None,
    extended_metrics_runner=None,
) -> tuple[int, dict]:
    requested_window = {"start": start.isoformat(), "end": end.isoformat()}
    if timeout_seconds <= 0:
        return EXIT_USAGE, {
            "ok": False, "status": "usage_error", "error": "timeout_must_be_positive",
            "requested_window": requested_window,
        }
    budget_seconds = min(timeout_seconds, MAX_SYNC_TIMEOUT_SECONDS)
    deadline = time.monotonic() + budget_seconds

    def remaining_budget() -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired("garmindb_sync", budget_seconds)
        return remaining

    if download_capability is not None:
        return EXIT_AUTHORIZATION, {
            "ok": False, "status": "activity_date_window_unsupported",
            "requested_window": requested_window,
        }
    try:
        parse_window(start.isoformat(), end.isoformat())
    except WindowError as exc:
        return EXIT_USAGE, {"ok": False, "status": "usage_error", "error": str(exc),
                            "requested_window": requested_window}
    capability_request: dict[str, object] = {"window": requested_window}
    try:
        require_capability(
            network_capability,
            scope="network",
            operation=SYNC_OPERATION,
            request=capability_request,
        )
    except CapabilityError:
        return EXIT_AUTHORIZATION, {
            "ok": False,
            "status": "network_authorization_required",
            "requested_window": requested_window,
        }
    try:
        require_capability(
            sync_capability,
            scope="sync",
            operation=SYNC_OPERATION,
            request=capability_request,
        )
    except CapabilityError:
        return EXIT_AUTHORIZATION, {
            "ok": False,
            "status": "sync_authorization_required",
            "requested_window": requested_window,
        }
    if plan_file is None:
        return EXIT_AUTHORIZATION, {
            "ok": False,
            "status": "sync_plan_required",
            "requested_window": requested_window,
        }
    try:
        plan = load_and_validate_sync_plan(
            plan_file,
            expected_start=start,
            expected_end=end,
        )
    except SyncPlanError as exc:
        return EXIT_AUTHORIZATION, {
            "ok": False,
            "status": "sync_plan_invalid",
            "error": str(exc),
            "requested_window": requested_window,
        }
    if config_dir is None:
        return EXIT_CONFIGURATION, {
            "ok": False,
            "status": "configuration_error",
            "error": "explicit_config_dir_required_for_bound_plan",
            "requested_window": requested_window,
        }
    if garmindb_python is None:
        return EXIT_CONFIGURATION, {
            "ok": False,
            "status": "configuration_error",
            "error": "trusted_garmindb_python_required",
            "requested_window": requested_window,
        }
    try:
        python_executable, cli_path = locate_garmindb_cli(garmindb_python)
        current_config = build_config_binding(Path(config_dir))
        planned_runner = plan["bindings"]["runner"]
        current_runner_files = {
            "interpreter": _runner_file_binding(python_executable),
            "cli": _runner_file_binding(cli_path),
            "adapter": _runner_file_binding(Path(__file__).resolve()),
        }
        if plan["bindings"]["config"] != current_config or any(
            planned_runner[name] != current_runner_files[name]
            for name in ("interpreter", "cli", "adapter")
        ):
            raise SyncPlanError("plan_bindings_mismatch")
    except SyncPlanError as exc:
        return EXIT_AUTHORIZATION, {
            "ok": False,
            "status": "sync_plan_invalid",
            "error": str(exc),
            "requested_window": requested_window,
        }
    except SyncConfigurationError as exc:
        return EXIT_CONFIGURATION, {
            "ok": False,
            "status": "configuration_error",
            "error": str(exc),
            "requested_window": requested_window,
        }

    runner = subprocess.run if runner is None else runner
    verifier = _verify_post_sync_state if post_sync_verifier is None else post_sync_verifier
    current_stage = "preflight"
    resources = ExitStack()
    try:
        remaining_budget()
        resources.enter_context(_sync_resource_lock(Path(config_dir)))
        before_fingerprint = _sync_database_fingerprint(Path(config_dir))
        remaining_budget()
        with prepare_windowed_config(
            Path(config_dir),
            start,
            end,
            expected_sha256=plan["bindings"]["config"]["sha256"],
            expected_token_store_sha256=plan["bindings"]["config"][
                "token_store_sha256"
            ],
            expected_data_root_path_sha256=plan["bindings"]["config"][
                "data_root_path_sha256"
            ],
            expected_data_root_identity_sha256=plan["bindings"]["config"][
                "data_root_identity_sha256"
            ],
            expected_db_dir_identity_sha256=plan["bindings"]["config"][
                "db_dir_identity_sha256"
            ],
        ) as temp_config_dir:
            temporary_config = temp_config_dir / CONFIG_NAME
            temporary_token_store = temp_config_dir / TOKEN_STORE_NAME
            temporary_config_sha256 = _file_sha256(temporary_config)
            temporary_token_store_sha256 = _file_sha256(temporary_token_store)
            # Re-read the runner bytes and isolated environment immediately before
            # invocation so a post-plan path or file replacement fails closed.
            if any(planned_runner[name] != _runner_file_binding(path) for name, path in (
                ("interpreter", python_executable), ("cli", cli_path),
                ("adapter", Path(__file__).resolve()),
            )):
                raise SyncConfigurationError("bound_runner_changed")
            current_runner = build_runner_binding(python_executable, cli_path)
            if plan["bindings"]["runner"] != current_runner:
                raise SyncConfigurationError("bound_runner_changed")
            current_bindings = {
                "config": build_config_binding(Path(config_dir)),
                "runner": current_runner,
            }
            plan = load_and_validate_sync_plan(
                Path(plan_file),
                expected_start=start,
                expected_end=end,
                expected_bindings=current_bindings,
            )
            if _file_sha256(temporary_config) != temporary_config_sha256:
                raise SyncConfigurationError("temporary_config_changed")
            if _file_sha256(temporary_token_store) != temporary_token_store_sha256:
                raise SyncConfigurationError("temporary_token_store_changed")
            commands = build_garmindb_commands(
                python_executable, cli_path, temp_config_dir,
                start=start, end=end, cli_sha256=current_runner["cli"]["sha256"],
                config_sha256=temporary_config_sha256,
                expires_at=plan["expires_at"],
            )
            stages = list(
                zip(("download", "import"), commands, strict=True)
            )
            consume_capability(
                network_capability,
                scope="network",
                operation=SYNC_OPERATION,
                request=capability_request,
            )
            consume_capability(
                sync_capability,
                scope="sync",
                operation=SYNC_OPERATION,
                request=capability_request,
            )
            for current_stage, command in stages:
                load_and_validate_sync_plan(
                    Path(plan_file), expected_start=start, expected_end=end,
                    expected_bindings=current_bindings,
                )
                if any(planned_runner[name] != _runner_file_binding(path) for name, path in (
                    ("interpreter", python_executable), ("cli", cli_path),
                    ("adapter", Path(__file__).resolve()),
                )):
                    raise SyncConfigurationError("bound_runner_changed")
                if _file_sha256(temporary_config) != temporary_config_sha256:
                    raise SyncConfigurationError("temporary_config_changed")
                # Download may persist refreshed tokens in this disposable store;
                # offline import must not compare that output with its input hash.
                if (current_stage == "download"
                        and _file_sha256(temporary_token_store) != temporary_token_store_sha256):
                    raise SyncConfigurationError("temporary_token_store_changed")
                completed = runner(
                    command,
                    cwd=temp_config_dir,
                    env=_sanitized_runner_environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=remaining_budget(),
                    check=False,
                )
                remaining_budget()
                exit_code, payload = classify_process_result(
                    completed.returncode, completed.stdout or ""
                )
                if exit_code != EXIT_OK:
                    if plan["bindings"]["config"] == build_config_binding(Path(config_dir)):
                        _persist_rotated_di_tokens(
                            Path(config_dir),
                            temporary_token_store,
                            expected_sha256=temporary_token_store_sha256,
                        )
                    payload["stage"] = current_stage
                    break
            else:
                if plan["bindings"]["config"] != build_config_binding(Path(config_dir)):
                    raise SyncConfigurationError("bound_config_changed_after_sync")
                _persist_rotated_di_tokens(
                    Path(config_dir),
                    temporary_token_store,
                    expected_sha256=temporary_token_store_sha256,
                )
                current_stage = "verification"
                remaining_budget()
                verification = verifier(
                    Path(config_dir),
                    start,
                    end,
                    before_fingerprint,
                )
                remaining_budget()
                stale_components = verification.get("stale_components") or []
                if stale_components:
                    exit_code = EXIT_SYNC_FAILURE
                    payload = {
                        "ok": False,
                        "status": "sync_incomplete",
                        "stages": [stage for stage, _ in stages],
                        "summary_analysis": "not_requested",
                        **verification,
                    }
                else:
                    if extended_metrics_runner is not None or runner is subprocess.run:
                        try:
                            ext_budget = remaining_budget()
                            ext_runner = (
                                subprocess.run
                                if extended_metrics_runner is None
                                else extended_metrics_runner
                            )
                            extended_metrics_result = _run_extended_metrics_sync(
                                start,
                                end,
                                timeout_seconds=ext_budget,
                                runner=ext_runner,
                            )
                        except subprocess.TimeoutExpired:
                            extended_metrics_result = {
                                "ok": False,
                                "status": "extended_sync_timeout",
                            }
                    else:
                        extended_metrics_result = {
                            "ok": True,
                            "status": "skipped_in_mocked_runner",
                        }
                    exit_code = EXIT_OK
                    payload = {
                        "ok": True,
                        "status": "sync_completed",
                        "stages": [stage for stage, _ in stages],
                        "summary_analysis": "not_requested",
                        "extended_metrics": extended_metrics_result,
                        **verification,
                    }
    except subprocess.TimeoutExpired:
        exit_code, payload = EXIT_TIMEOUT, {
            "ok": False,
            "status": "sync_timeout",
            "stage": current_stage,
        }
    except (CapabilityError, SyncPlanError) as exc:
        exit_code, payload = EXIT_AUTHORIZATION, {
            "ok": False,
            "status": "authorization_expired_or_plan_changed",
            "error_type": type(exc).__name__,
        }
    except SyncConfigurationError as exc:
        exit_code, payload = EXIT_CONFIGURATION, {
            "ok": False,
            "status": "configuration_error",
            "error": str(exc),
        }
    except SyncVerificationError as exc:
        exit_code, payload = EXIT_SYNC_FAILURE, {
            "ok": False,
            "status": "post_sync_verification_failed",
            "error": str(exc),
        }
    except BlockingIOError:
        exit_code, payload = EXIT_SYNC_FAILURE, {
            "ok": False, "status": "sync_already_running", "stage": current_stage,
        }
    except Exception as exc:
        exit_code, payload = EXIT_SYNC_FAILURE, {
            "ok": False,
            "status": "sync_failed",
            "error_type": type(exc).__name__,
        }
    finally:
        resources.close()
    payload["requested_window"] = requested_window
    payload["timeout_budget_seconds"] = budget_seconds
    return exit_code, payload


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        emit({"ok": False, "status": "usage_error", "error": "command_required"})
        return EXIT_USAGE

    try:
        start, end = parse_window(args.start, args.end)
    except WindowError as exc:
        emit({"ok": False, "status": "usage_error", "error": str(exc)})
        return EXIT_USAGE

    requested_window = {"start": start.isoformat(), "end": end.isoformat()}
    if args.allow_download:
        emit({
            "ok": False, "status": "activity_date_window_unsupported",
            "requested_window": requested_window,
        })
        return EXIT_AUTHORIZATION
    requested_gates = list(SYNC_BASE_GATES)

    config_dir_val = args.config_dir
    garmindb_python_val = args.garmindb_python
    if getattr(args, "auto_env", False) or os.environ.get("GARMINDB_AUTO_ENV") == "1":
        if not config_dir_val:
            def_cfg = default_config_dir()
            if def_cfg:
                config_dir_val = str(def_cfg)
        if not garmindb_python_val:
            def_py = default_garmindb_python()
            if def_py:
                garmindb_python_val = str(def_py)

    if args.dry_run:
        if args.plan_file:
            emit(
                {
                    "ok": False,
                    "status": "usage_error",
                    "error": "plan_file_not_allowed_for_dry_run",
                    "requested_window": requested_window,
                }
            )
            return EXIT_USAGE
        plan_written = False
        plan_path = None
        if args.plan_output:
            if not config_dir_val or not garmindb_python_val:
                emit(
                    {
                        "ok": False,
                        "status": "usage_error",
                        "error": "plan_output_requires_explicit_config_and_runner",
                        "requested_window": requested_window,
                    }
                )
                return EXIT_USAGE
            try:
                bindings = build_sync_bindings(
                    Path(config_dir_val).expanduser(),
                    Path(garmindb_python_val).expanduser(),
                )
                plan = build_sync_plan(
                    start,
                    end,
                    ttl_seconds=args.plan_ttl_seconds,
                    bindings=bindings,
                    gates=requested_gates,
                )
                plan_path = write_sync_plan_atomic(Path(args.plan_output), plan)
                plan_written = True
            except (OSError, SyncConfigurationError, SyncPlanError) as exc:
                emit(
                    {
                        "ok": False,
                        "status": "plan_write_failed",
                        "error": str(exc),
                        "requested_window": requested_window,
                    }
                )
                return EXIT_CONFIGURATION
        emit(
            {
                "ok": True,
                "status": "dry_run",
                "network_accessed": False,
                "requested_window": requested_window,
                "plan_written": plan_written,
                **({"plan_file": str(plan_path)} if plan_path else {}),
            }
        )
        return EXIT_OK

    if args.plan_output:
        emit(
            {
                "ok": False,
                "status": "usage_error",
                "error": "plan_output_requires_dry_run",
                "requested_window": requested_window,
            }
        )
        return EXIT_USAGE

    if not args.allow_network:
        emit(
            {
                "ok": False,
                "status": "network_authorization_required",
                "requested_window": requested_window,
            }
        )
        return EXIT_AUTHORIZATION

    if not args.allow_sync:
        emit(
            {
                "ok": False,
                "status": "sync_authorization_required",
                "requested_window": requested_window,
            }
        )
        return EXIT_AUTHORIZATION

    if not args.plan_file:
        emit(
            {
                "ok": False,
                "status": "sync_plan_required",
                "requested_window": requested_window,
            }
        )
        return EXIT_AUTHORIZATION

    network_capability = issue_capability(
        scope="network",
        operation=SYNC_OPERATION,
        request={"window": requested_window},
    )
    sync_capability = issue_capability(
        scope="sync",
        operation=SYNC_OPERATION,
        request={"window": requested_window},
    )
    exit_code, payload = execute_sync(
        start,
        end,
        network_capability=network_capability,
        sync_capability=sync_capability,
        plan_file=Path(args.plan_file).expanduser(),
        config_dir=Path(config_dir_val).expanduser() if config_dir_val else None,
        garmindb_python=(
            Path(garmindb_python_val).expanduser()
            if garmindb_python_val
            else None
        ),
        timeout_seconds=args.timeout_seconds,
    )
    emit(payload)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
