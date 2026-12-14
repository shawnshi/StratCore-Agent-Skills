#!/usr/bin/env node
/**
 * Post-Write OOXML Theme Palette & Font Injector for tool-web-slide PPTX Bridge (v3.4).
 *
 * Delegates to the single-source Python OOXML theme engine (`scripts/_ooxml_theme.py`)
 * with Zip-Slip path containment, XML DTD/ENTITY rejection (XXE-safe even when `defusedxml` is absent),
 * `<p:clrMap>` polarity alignment, and cross-platform Python discovery (`PYTHON` env -> `python` -> `py -3` -> `python3`).
 */

const { execFileSync, spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const REQUIRED_SLOTS = [
  "dk1", "lt1", "dk2", "lt2",
  "accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
  "hlink", "folHlink",
];
const HEX6_RE = /^[0-9A-Fa-f]{6}$/;

function validateThemeObject(theme) {
  if (!theme || typeof theme !== "object") {
    throw new Error("THEME must be an object with { name, headFontFace, bodyFontFace, colors }.");
  }
  if (!theme.colors || typeof theme.colors !== "object") {
    throw new Error("THEME.colors is required.");
  }
  for (const key of REQUIRED_SLOTS) {
    const val = String(theme.colors[key] || "").trim();
    if (!HEX6_RE.test(val)) {
      throw new Error(
        `Invalid hex color for THEME.colors.${key}=${JSON.stringify(theme.colors[key])}. Pass 6-digit hex without '#' (e.g. "005EB8").`
      );
    }
  }
}

function resolvePythonRunner() {
  const candidates = [];
  if (process.env.PYTHON) candidates.push([process.env.PYTHON, []]);
  if (process.platform === "win32") {
    candidates.push(["python", []], ["py", ["-3"]], ["python3", []]);
  } else {
    candidates.push(["python3", []], ["python", []]);
  }
  for (const [bin, prefixArgs] of candidates) {
    const probe = spawnSync(
      bin,
      [...prefixArgs, "-c", "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"],
      { stdio: "ignore", windowsHide: true }
    );
    if (probe && probe.status === 0) {
      return { bin, prefixArgs };
    }
  }
  throw new Error("No working Python >= 3.10 interpreter found in PATH (checked PYTHON, python, py -3, python3).");
}

async function applyTheme(pptxPath, theme) {
  validateThemeObject(theme);
  const absPptx = path.resolve(pptxPath);
  if (!fs.existsSync(absPptx)) {
    throw new Error(`PPTX file not found: ${absPptx}`);
  }
  const ooxmlScript = path.join(__dirname, "_ooxml_theme.py");
  if (!fs.existsSync(ooxmlScript)) {
    throw new Error(`Missing single-source OOXML theme script: ${ooxmlScript}`);
  }

  const runner = resolvePythonRunner();
  execFileSync(runner.bin, [...runner.prefixArgs, "-B", "-X", "utf8", ooxmlScript, absPptx, JSON.stringify(theme)], {
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  });
  return absPptx;
}

if (require.main === module) {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error("Usage: node scripts/apply_theme.js <deck.pptx> <theme.json>");
    process.exit(1);
  }
  const pptxFile = args[0];
  const rawThemeText = fs.readFileSync(path.resolve(args[1]), "utf-8").replace(/^\uFEFF/, "");
  const themeObj = JSON.parse(rawThemeText);
  applyTheme(pptxFile, themeObj)
    .then((out) => console.log(`[OK] Applied OOXML theme '${themeObj.name || "Custom"}' -> ${out}`))
    .catch((err) => {
      const stderrText = err && err.stderr ? Buffer.from(err.stderr).toString("utf-8").trim() : "";
      console.error(`[ERROR] ${err.message}${stderrText ? "\n" + stderrText : ""}`);
      process.exit(1);
    });
}

module.exports = { applyTheme, validateThemeObject };
