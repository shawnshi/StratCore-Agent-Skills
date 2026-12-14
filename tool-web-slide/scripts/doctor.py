#!/usr/bin/env python3
"""
Single-Command Engineering Health Gate for tool-web-slide (v4.0).

Verifies five structural and supply invariants with zero third-party dependencies:
1. Python Syntax, AST Unused-Import & `subprocess.run(..., timeout=...)` hygiene across `scripts/*.py`.
2. JavaScript `node --check` syntax validation across `scripts/apply_theme.js` and `scripts/js/*.js`.
3. Single-source Design Token parity (`references/theme-tokens.json` vs `assets/*.css` & `_ooxml_theme.py`).
4. `SKILL.md` YAML frontmatter & `resource-manifest.json` SHA-256 integrity (`0` mismatches).
5. Optional `--full`: executes fast pure-Python unit suite (`scripts/test_unit.py`).
"""

from __future__ import annotations
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sync_tokens  # noqa: E402

TEXT_SUFFIXES = {
    ".py", ".js", ".mjs", ".cjs", ".json", ".css", ".html", ".md", ".txt", ".svg", ".yaml", ".yml",
}


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def _sha256_file(path: Path, normalize_lf: bool = True) -> str:
    raw = path.read_bytes()
    if normalize_lf and path.suffix.lower() in TEXT_SUFFIXES:
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _is_type_checking_if(node: ast.If) -> bool:
    test = node.test
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return True
    return False


def check_python_ast_hygiene() -> dict[str, Any]:
    py_files = sorted(SCRIPT_DIR.glob("*.py"))
    errors: list[str] = []

    for py_path in py_files:
        src = py_path.read_text(encoding="utf-8-sig")
        lines = src.splitlines()
        try:
            tree = ast.parse(src, filename=str(py_path))
        except SyntaxError as exc:
            errors.append(f"SyntaxError in {py_path.name}:{exc.lineno}: {exc.msg}")
            continue

        # Collect imports outside `if TYPE_CHECKING:` blocks
        skip_lines: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.If) and _is_type_checking_if(node):
                for child in ast.walk(node):
                    if hasattr(child, "lineno"):
                        skip_lines.add(int(child.lineno))

        imports: list[tuple[str, int]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if int(node.lineno) in skip_lines:
                    continue
                if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                    continue
                line_txt = lines[node.lineno - 1] if 1 <= node.lineno <= len(lines) else ""
                if "# noqa" in line_txt:
                    continue
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    bound = alias.asname or alias.name.split(".")[0]
                    imports.append((bound, int(node.lineno)))

        referenced: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                referenced.add(node.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isidentifier():
                referenced.add(node.value)

        for bound, ln in imports:
            if bound not in referenced:
                errors.append(f"Unused import {bound!r} in scripts/{py_path.name}:{ln}")

        # Enforce explicit timeout= on every subprocess.run(...) call
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                is_subproc_run = (
                    isinstance(fn, ast.Attribute)
                    and fn.attr == "run"
                    and isinstance(fn.value, ast.Name)
                    and fn.value.id == "subprocess"
                )
                if is_subproc_run:
                    kw_names = {kw.arg for kw in node.keywords if kw.arg}
                    if "timeout" not in kw_names:
                        errors.append(
                            f"Missing timeout= argument on subprocess.run() in scripts/{py_path.name}:{node.lineno}"
                        )

    return {"ok": not errors, "filesChecked": len(py_files), "errors": errors}


def check_js_syntax() -> dict[str, Any]:
    node_bin = shutil.which("node")
    js_files = [SCRIPT_DIR / "apply_theme.js"] + sorted((SCRIPT_DIR / "js").glob("*.js"))
    js_files = [p for p in js_files if p.is_file()]
    errors: list[str] = []
    if not node_bin:
        return {"ok": False, "filesChecked": len(js_files), "errors": ["Node.js binary not found in PATH"]}

    for js_path in js_files:
        try:
            res = subprocess.run(
                [node_bin, "--check", str(js_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
        except subprocess.TimeoutExpired:
            errors.append(f"Timed out checking JS syntax for {js_path.relative_to(SKILL_ROOT)}")
            continue
        if res.returncode != 0:
            errors.append(f"JS syntax error in {js_path.relative_to(SKILL_ROOT)}: {res.stderr or res.stdout}")
    return {"ok": not errors, "filesChecked": len(js_files), "errors": errors}


def check_skill_and_manifest() -> dict[str, Any]:
    errors: list[str] = []
    skill_md = SKILL_ROOT / "SKILL.md"
    if not skill_md.is_file():
        errors.append("Missing SKILL.md at skill root")
    else:
        txt = skill_md.read_text(encoding="utf-8-sig")
        fm = re.match(r"^---\r?\n(.*?)\r?\n---", txt, re.DOTALL)
        if not fm:
            errors.append("SKILL.md missing valid YAML frontmatter block")
        else:
            fm_body = fm.group(1)
            if not re.search(r"^name:\s*tool-web-slide\s*$", fm_body, re.MULTILINE):
                errors.append("SKILL.md frontmatter missing 'name: tool-web-slide'")
            if not re.search(r"^description:\s*\S+", fm_body, re.MULTILINE):
                errors.append("SKILL.md frontmatter missing non-empty 'description:'")

    manifest_path = SKILL_ROOT / "resource-manifest.json"
    entries_checked = 0
    if not manifest_path.is_file():
        errors.append("Missing resource-manifest.json at skill root")
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        normalize_lf = manifest.get("text_hash_normalization") == "LF"
        for section in ("top_level_file_hashes", "resource_file_hashes", "declared_local_dependencies"):
            for item in manifest.get(section) or []:
                rel = str(item.get("path") or "")
                expected = str(item.get("sha256") or "")
                if not rel or not expected:
                    continue
                target = (SKILL_ROOT / rel).resolve()
                entries_checked += 1
                if not target.is_relative_to(SKILL_ROOT.resolve()) or not target.is_file():
                    errors.append(f"Manifest missing/blocked file: {rel}")
                    continue
                actual = _sha256_file(target, normalize_lf=normalize_lf)
                if actual != expected:
                    errors.append(f"Manifest SHA-256 mismatch on {rel}: expected {expected[:12]}, got {actual[:12]}")

    return {"ok": not errors, "manifestEntries": entries_checked, "errors": errors}


def run_doctor(full: bool = False) -> dict[str, Any]:
    py_res = check_python_ast_hygiene()
    js_res = check_js_syntax()
    tok_res = sync_tokens.verify_theme_token_parity()
    man_res = check_skill_and_manifest()

    checks: dict[str, Any] = {
        "pythonAstHygiene": py_res,
        "jsSyntax": js_res,
        "tokenParity": tok_res,
        "manifestAndFrontmatter": man_res,
    }

    if full:
        unit_errs: list[str] = []
        try:
            res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / "test_unit.py")],
                cwd=str(SKILL_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            if res.returncode != 0:
                unit_errs.append(res.stderr or res.stdout or f"test_unit.py exited with {res.returncode}")
        except subprocess.TimeoutExpired:
            unit_errs.append("test_unit.py exceeded 60s timeout")
        checks["unitSuite"] = {"ok": not unit_errs, "errors": unit_errs}

    ok = all(bool(section.get("ok")) for section in checks.values())
    return {"ok": ok, "checks": checks}


def main() -> None:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Run engineering health checks for tool-web-slide.")
    parser.add_argument("--full", action="store_true", help="Also execute fast pure-Python unit suite (scripts/test_unit.py).")
    parser.add_argument("--json", action="store_true", help="Print structured JSON report.")
    args = parser.parse_args()

    report = run_doctor(full=args.full)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for name, sec in report["checks"].items():
            status = "PASS" if sec.get("ok") else "FAIL"
            print(f"[{status}] {name}")
            for err in sec.get("errors") or []:
                print(f"  - {err}", file=sys.stderr if not sec.get("ok") else sys.stdout)
        print(f"[{'OK' if report['ok'] else 'FAIL'}] tool-web-slide doctor completed.")
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
