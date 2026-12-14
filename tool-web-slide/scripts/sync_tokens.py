#!/usr/bin/env python3
"""
Theme Token Parity Checker & Single-Source Verifier for tool-web-slide (v4.0).

Verifies that `references/theme-tokens.json`, `_ooxml_theme.OOXML_THEMES`, and CSS token values
in `assets/core.css`, `assets/winning.css`, and `assets/magazine.css` remain 100% synchronized.
"""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _ooxml_theme  # noqa: E402


def verify_theme_token_parity(tokens_path: Path | None = None) -> dict[str, Any]:
    tpath = tokens_path or (SKILL_ROOT / "references" / "theme-tokens.json")
    data = json.loads(tpath.read_text(encoding="utf-8-sig"))
    themes = data.get("themes", {})
    errors: list[str] = []
    checked_pairs = 0

    for theme_key, t_entry in themes.items():
        css_rel = t_entry.get("cssAsset", "")
        css_file = (SKILL_ROOT / css_rel).resolve()
        if not css_file.is_file():
            errors.append(f"Missing CSS stylesheet {css_rel!r} for theme {theme_key!r}")
            continue
        css_upper = css_file.read_text(encoding="utf-8-sig").upper()

        for mode_key, m_spec in t_entry.get("modes", {}).items():
            try:
                _ooxml_theme.validate_theme_dict(m_spec)
            except Exception as exc:
                errors.append(f"Invalid OOXML schema in ({theme_key}, {mode_key}): {exc}")
                continue
            ooxml_loaded = _ooxml_theme.OOXML_THEMES.get((theme_key, mode_key))
            if not ooxml_loaded or ooxml_loaded.get("colors") != {k: v.upper() for k, v in m_spec["colors"].items()}:
                errors.append(f"_ooxml_theme.OOXML_THEMES mismatch on ({theme_key}, {mode_key})")

            parity_map = m_spec.get("cssParity", {})
            for css_var, expected_hex in parity_map.items():
                hex_u = expected_hex.upper().lstrip("#")
                pat = re.compile(rf"{re.escape(css_var.upper())}\s*:[^;]*#{hex_u}\b")
                if not pat.search(css_upper):
                    errors.append(
                        f"CSS parity drift on ({theme_key}, {mode_key}) in {css_rel}: {css_var} missing #{hex_u}"
                    )
            checked_pairs += 1

    return {
        "ok": len(errors) == 0,
        "checkedPairs": checked_pairs,
        "errors": errors,
    }


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def main() -> None:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Verify references/theme-tokens.json parity with CSS & OOXML palettes.")
    parser.add_argument("--check", action="store_true", help="Run non-mutating parity verification and exit non-zero on drift.")
    parser.parse_args()

    res = verify_theme_token_parity()
    if res["ok"]:
        print(f"[OK] Verified {res['checkedPairs']} theme/mode palette(s) against CSS & OOXML (0 drift)")
        sys.exit(0)
    print(f"[FAIL] Detected {len(res['errors'])} token parity error(s):", file=sys.stderr)
    for err in res["errors"]:
        print(f"  - {err}", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
