#!/usr/bin/env python3
"""
Style-driven SVG diagram generator.

Usage:
  python3 generate-from-template.py <template-type> <output-path> [data-json]

This generator intentionally does more than "fill a template".
It encodes the visual language from the documented style guides so the output
tracks the showcase quality more closely than the previous generic renderer.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from types import ModuleType
from typing import Dict, List, Optional, Sequence, Set, Tuple
from xml.sax.saxutils import escape

Point = Tuple[float, float]
Bounds = Tuple[float, float, float, float]

SCRIPT_DIR = os.path.dirname(__file__)
TEMPLATE_DIR = os.path.join(SCRIPT_DIR, "..", "templates")
DEFAULT_VIEWBOX = {
    "architecture": (960, 600),
    "data-flow": (960, 600),
    "flowchart": (960, 640),
    "sequence": (960, 700),
    "comparison": (960, 620),
    "timeline": (960, 520),
    "mind-map": (960, 620),
    "agent": (960, 700),
    "memory": (960, 720),
    "use-case": (960, 600),
    "class": (960, 700),
    "state-machine": (960, 620),
    "er-diagram": (960, 680),
    "network-topology": (960, 620),
    "deployment-topology": (1160, 620),
    "swimlane": (1160, 620),
    "quadrant": (960, 640),
    "pyramid": (960, 600),
    "radar": (960, 620),
    "sankey": (1160, 560),
    "gantt": (1160, 580),
    "burndown": (960, 560),
}

SUPPORTED_TEMPLATE_TYPES: Set[str] = set(DEFAULT_VIEWBOX) | {
    "agent-architecture",
    "comparison-matrix",
}

SUPPORTED_NODE_KINDS: Set[str] = {
    "rect",
    "double_rect",
    "cylinder",
    "document",
    "folder",
    "terminal",
    "hexagon",
    "circle_cluster",
    "user_avatar",
    "bot",
    "speech",
    "icon_box",
    "diamond",
    "circle",
    "ellipse",
    "actor",
    "entity",
    "state",
    "initial",
    "final",
    "terminator",
    "participant",
    "use-case",
    "timeline-event",
    "milestone",
    "process",
    "external-entity",
    "data-store",
    "trapezoid",
    "polygon",
    "bar",
    "label",
}

SUPPORTED_PORTS: Set[str] = {
    "left",
    "right",
    "top",
    "bottom",
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
}

SAFE_FILTER_IDS: Set[str] = {
    "shadowSoft",
    "shadowGlass",
    "glowBlue",
    "glowPurple",
    "glowGreen",
    "glowOrange",
}

SAFE_MARKER_IDS: Set[str] = set(MARKER_IDS.values()) if "MARKER_IDS" in globals() else {
    "arrowA", "arrowB", "arrowC", "arrowE", "arrowF", "arrowG", "arrowH",
    "erOne", "erMany", "erZeroOne", "erZeroMany",
}

FLOW_ALIASES = {
    "main": "control",
    "api": "control",
    "control": "control",
    "write": "write",
    "read": "read",
    "data": "data",
    "async": "async",
    "feedback": "feedback",
    "neutral": "neutral",
}

MARKER_IDS = {
    "control": "arrowA",
    "write": "arrowB",
    "read": "arrowC",
    "data": "arrowE",
    "async": "arrowF",
    "feedback": "arrowG",
    "neutral": "arrowH",
}

STYLE_PROFILES: Dict[int, Dict[str, object]] = {
    1: {
        "name": "Flat Icon",
        "font_family": "'Helvetica Neue', Helvetica, Arial, 'PingFang SC', 'Microsoft YaHei', 'Microsoft JhengHei', 'SimHei', sans-serif",
        "background": "#ffffff",
        "shadow": True,
        "title_align": "center",
        "title_fill": "#111827",
        "title_size": 28,
        "subtitle_fill": "#4b5563",
        "subtitle_size": 14,
        "node_fill": "#ffffff",
        "node_stroke": "#64748b",
        "node_radius": 10,
        "node_shadow": "url(#shadowSoft)",
        "section_fill": "none",
        "section_stroke": "#94a3b8",
        "section_dash": "6 5",
        "section_label_fill": "#1d4ed8",
        "section_sub_fill": "#475569",
        "title_divider": False,
        "section_upper": True,
        "arrow_width": 2.1,
        "arrow_colors": {
            "control": "#6d28d9",
            "write": "#047857",
            "read": "#1d4ed8",
            "data": "#b45309",
            "async": "#0f766e",
            "feedback": "#b91c1c",
            "neutral": "#4b5563",
        },
        "arrow_label_bg": "#ffffff",
        "arrow_label_opacity": 0.95,
        "arrow_label_fill": "#374151",
        "type_label_fill": "#4b5563",
        "type_label_size": 11,
        "text_primary": "#111827",
        "text_secondary": "#4b5563",
        "text_muted": "#4b5563",
        "legend_fill": "#374151",
    },
    2: {
        "name": "Dark Terminal",
        "font_family": "'SF Mono', 'Fira Code', Menlo, 'Microsoft YaHei', 'SimHei', monospace",
        "background": "#0f172a",
        "shadow": False,
        "title_align": "center",
        "title_fill": "#e2e8f0",
        "title_size": 28,
        "subtitle_fill": "#94a3b8",
        "subtitle_size": 14,
        "node_fill": "#111827",
        "node_stroke": "#334155",
        "node_radius": 10,
        "node_shadow": "",
        "section_fill": "rgba(15,23,42,0.28)",
        "section_stroke": "#475569",
        "section_dash": "7 6",
        "section_label_fill": "#38bdf8",
        "section_sub_fill": "#94a3b8",
        "title_divider": False,
        "section_upper": True,
        "arrow_width": 2.1,
        "arrow_colors": {
            "control": "#c084fc",
            "write": "#34d399",
            "read": "#38bdf8",
            "data": "#fb7185",
            "async": "#fbbf24",
            "feedback": "#fb923c",
            "neutral": "#94a3b8",
        },
        "arrow_label_bg": "#0f172a",
        "arrow_label_opacity": 0.92,
        "arrow_label_fill": "#e2e8f0",
        "type_label_fill": "#94a3b8",
        "type_label_size": 11,
        "text_primary": "#e2e8f0",
        "text_secondary": "#94a3b8",
        "text_muted": "#94a3b8",
        "legend_fill": "#cbd5e1",
    },
    3: {
        "name": "Blueprint",
        "font_family": "'SF Mono', 'Fira Code', Menlo, 'Microsoft YaHei', 'SimHei', monospace",
        "background": "#082f49",
        "shadow": False,
        "title_align": "center",
        "title_fill": "#e0f2fe",
        "title_size": 28,
        "subtitle_fill": "#7dd3fc",
        "subtitle_size": 14,
        "node_fill": "#0b3b5e",
        "node_stroke": "#67e8f9",
        "node_radius": 8,
        "node_shadow": "",
        "section_fill": "none",
        "section_stroke": "#38bdf8",
        "section_dash": "6 4",
        "section_label_fill": "#67e8f9",
        "section_sub_fill": "#7dd3fc",
        "title_divider": False,
        "section_upper": True,
        "arrow_width": 2.0,
        "arrow_colors": {
            "control": "#67e8f9",
            "write": "#34d399",
            "read": "#38bdf8",
            "data": "#fde047",
            "async": "#c084fc",
            "feedback": "#fb7185",
            "neutral": "#bae6fd",
        },
        "arrow_label_bg": "#082f49",
        "arrow_label_opacity": 0.92,
        "arrow_label_fill": "#e0f2fe",
        "type_label_fill": "#7dd3fc",
        "type_label_size": 11,
        "text_primary": "#e0f2fe",
        "text_secondary": "#bae6fd",
        "text_muted": "#7dd3fc",
        "legend_fill": "#bae6fd",
    },
    4: {
        "name": "Notion Clean",
        "font_family": "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, 'PingFang SC', 'Microsoft YaHei', 'Microsoft JhengHei', 'SimHei', sans-serif",
        "background": "#ffffff",
        "shadow": False,
        "title_align": "left",
        "title_fill": "#111827",
        "title_size": 20,
        "subtitle_fill": "#4b5563",
        "subtitle_size": 13,
        "node_fill": "#f9fafb",
        "node_stroke": "#64748b",
        "node_radius": 4,
        "node_shadow": "",
        "section_fill": "none",
        "section_stroke": "#94a3b8",
        "section_dash": "",
        "section_label_fill": "#4b5563",
        "section_sub_fill": "#64748b",
        "title_divider": True,
        "section_upper": True,
        "arrow_width": 1.8,
        "arrow_colors": {
            "control": "#1d4ed8",
            "write": "#0f766e",
            "read": "#1d4ed8",
            "data": "#334155",
            "async": "#4b5563",
            "feedback": "#4b5563",
            "neutral": "#64748b",
        },
        "arrow_label_bg": "#ffffff",
        "arrow_label_opacity": 0.96,
        "arrow_label_fill": "#374151",
        "type_label_fill": "#4b5563",
        "type_label_size": 11,
        "text_primary": "#111827",
        "text_secondary": "#374151",
        "text_muted": "#4b5563",
        "legend_fill": "#374151",
    },
    5: {
        "name": "Glassmorphism",
        "font_family": "'Helvetica Neue', Helvetica, Arial, 'PingFang SC', 'Microsoft YaHei', 'Microsoft JhengHei', 'SimHei', sans-serif",
        "background": "#0f172a",
        "shadow": True,
        "title_align": "center",
        "title_fill": "#f8fafc",
        "title_size": 28,
        "subtitle_fill": "#cbd5e1",
        "subtitle_size": 14,
        "node_fill": "rgba(255,255,255,0.12)",
        "node_stroke": "rgba(255,255,255,0.38)",
        "node_radius": 16,
        "node_shadow": "url(#shadowGlass)",
        "section_fill": "rgba(255,255,255,0.05)",
        "section_stroke": "rgba(255,255,255,0.24)",
        "section_dash": "7 6",
        "section_label_fill": "#e2e8f0",
        "section_sub_fill": "#94a3b8",
        "title_divider": False,
        "section_upper": True,
        "arrow_width": 2.1,
        "arrow_colors": {
            "control": "#c084fc",
            "write": "#34d399",
            "read": "#60a5fa",
            "data": "#fb923c",
            "async": "#f472b6",
            "feedback": "#fbbf24",
            "neutral": "#cbd5e1",
        },
        "arrow_label_bg": "rgba(15,23,42,0.82)",
        "arrow_label_opacity": 1,
        "arrow_label_fill": "#f1f5f9",
        "type_label_fill": "#cbd5e1",
        "type_label_size": 11,
        "text_primary": "#f8fafc",
        "text_secondary": "#cbd5e1",
        "text_muted": "#94a3b8",
        "legend_fill": "#cbd5e1",
    },
    6: {
        "name": "Warm Editorial",
        "font_family": "'Helvetica Neue', Helvetica, Arial, 'PingFang SC', 'Microsoft YaHei', 'Microsoft JhengHei', 'SimHei', sans-serif",
        "background": "#f8f6f3",
        "shadow": False,
        "title_align": "left",
        "title_fill": "#141413",
        "title_size": 24,
        "subtitle_fill": "#57534e",
        "subtitle_size": 13,
        "node_fill": "#fffcf7",
        "node_stroke": "#78716c",
        "node_radius": 10,
        "node_shadow": "",
        "section_fill": "none",
        "section_stroke": "#a8a29e",
        "section_dash": "5 4",
        "section_label_fill": "#78593a",
        "section_sub_fill": "#57534e",
        "title_divider": True,
        "section_upper": True,
        "arrow_width": 2.0,
        "arrow_colors": {
            "control": "#b5492a",
            "write": "#3f6212",
            "read": "#0369a1",
            "data": "#92400e",
            "async": "#6b21a8",
            "feedback": "#9f1239",
            "neutral": "#57534e",
        },
        "arrow_label_bg": "#f8f6f3",
        "arrow_label_opacity": 0.96,
        "arrow_label_fill": "#44403c",
        "type_label_fill": "#57534e",
        "type_label_size": 11,
        "text_primary": "#141413",
        "text_secondary": "#44403c",
        "text_muted": "#57534e",
        "legend_fill": "#44403c",
    },
    7: {
        "name": "Clean Green",
        "font_family": "'Helvetica Neue', Helvetica, Arial, 'PingFang SC', 'Microsoft YaHei', 'Microsoft JhengHei', 'SimHei', sans-serif",
        "background": "#ffffff",
        "shadow": False,
        "title_align": "left",
        "title_fill": "#0f172a",
        "title_size": 24,
        "subtitle_fill": "#475569",
        "subtitle_size": 13,
        "node_fill": "#ffffff",
        "node_stroke": "#64748b",
        "node_radius": 12,
        "node_shadow": "",
        "section_fill": "none",
        "section_stroke": "#94a3b8",
        "section_dash": "5 4",
        "section_label_fill": "#047857",
        "section_sub_fill": "#475569",
        "title_divider": True,
        "section_upper": True,
        "arrow_width": 2.0,
        "arrow_colors": {
            "control": "#047857",
            "write": "#0f766e",
            "read": "#0369a1",
            "data": "#b45309",
            "async": "#4338ca",
            "feedback": "#6d28d9",
            "neutral": "#475569",
        },
        "arrow_label_bg": "#ffffff",
        "arrow_label_opacity": 0.96,
        "arrow_label_fill": "#334155",
        "type_label_fill": "#475569",
        "type_label_size": 11,
        "text_primary": "#0f172a",
        "text_secondary": "#334155",
        "text_muted": "#475569",
        "legend_fill": "#334155",
    },
}

SUPPORTED_PROFILES: Set[str] = {
    "standalone",
    "web-slide",
    "journal-single",
    "journal-double",
}

JOURNAL_PHYSICAL_MM: Dict[str, float] = {
    "journal-single": 89.0,
    "journal-double": 183.0,
}

JOURNAL_CANVAS_PX: Dict[str, float] = {
    "journal-single": 336.0,
    "journal-double": 692.0,
}


@dataclass
class Node:
    node_id: str
    kind: str
    shape: str
    data: Dict[str, object]
    bounds: Bounds
    cx: float
    cy: float


_INVALID_XML_RE = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]"
)
_PAINT_RE = re.compile(
    r"^(?:#[0-9a-fA-F]{3,8}|(?:rgb|rgba|hsl|hsla)\([0-9.,%+\-\s]+\)|var\(--[A-Za-z0-9_-]+\)|[A-Za-z]+)$"
)
_DASH_RE = re.compile(r"^(?:none|[0-9]+(?:\.[0-9]+)?(?:[ ,]+[0-9]+(?:\.[0-9]+)?)*)$")
_SAFE_FONT_RE = re.compile(r"^[A-Za-z0-9_',\-\s]+$")
_SAFE_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.:-]{0,127}$")
_RICH_SCRIPT_RE = re.compile(r"([_^])\{([^{}]{1,24})\}")

TOP_LEVEL_FIELDS: Set[str] = {
    "template_type", "profile", "show_header", "panel_label", "rounded_elbows", "scoped_ids",
    "title", "subtitle", "description", "style", "style_overrides",
    "width", "height", "viewBox", "containers", "nodes", "arrows", "legend",
    "legend_x", "legend_y", "legend_position", "legend_box", "legend_box_fill",
    "legend_box_opacity", "footer", "footer_x", "footer_y", "footer_position",
    "window_controls", "meta_left", "meta_center", "meta_right", "meta_fill", "meta_size",
    "blueprint_title_block", "layout", "_layout_stats", "_renderer_prepared",
}
NODE_FIELDS: Set[str] = {
    "id", "kind", "shape", "x", "y", "width", "height", "r", "rx", "label",
    "name", "title", "sublabel", "type_label", "fill", "stroke", "stroke_width",
    "filter", "glow", "flat", "accent_fill", "header_fill", "header_dots",
    "prompt_fill", "line_stroke", "icon_fill", "icon_stroke", "body_fill", "tags",
    "attributes", "auto_place", "offset_y", "semantic_type", "type", "side", "layout",
    "container_id", "container", "parent", "group",
    "top_width_ratio", "points", "fill_opacity", "progress", "text_anchor",
}
ARROW_FIELDS: Set[str] = {
    "source", "target", "x1", "y1", "x2", "y2", "source_port", "target_port",
    "route_points", "corridor_x", "corridor_y", "routing_padding", "port_clearance",
    "flow", "color", "marker", "marker_start", "marker_end", "curve", "stroke_width", "stroke_dasharray",
    "dashed", "opacity", "label", "label_dx", "label_dy", "label_style",
    "semantic_source", "semantic_target", "semantic_type", "sequence_message_type",
    "participant", "event", "from_cardinality", "to_cardinality", "type",
}
CONTAINER_FIELDS: Set[str] = {
    "id", "name", "kind", "x", "y", "width", "height", "rx", "fill", "stroke", "stroke_dasharray",
    "label", "subtitle", "header_text", "header_prefix", "header_separator",
    "header_height", "preserve_case", "side_label", "side_label_x", "side_label_y",
    "side_label_fill", "side_label_size", "side_label_weight", "side_label_anchor", "layout_padding",
}


def _reject_unknown_fields(mapping: Dict[str, object], allowed: Set[str], path: str) -> None:
    unknown = sorted(set(mapping) - allowed)
    if unknown:
        raise ValueError(f"{_path(path, unknown[0])} is not a supported field")


def _path(parent: str, field: object) -> str:
    return f"{parent}[{field}]" if isinstance(field, int) else f"{parent}.{field}"


def _require_mapping(value: object, path: str) -> Dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{path} must be an object")
    return value


def _require_list(value: object, path: str) -> List[object]:
    if not isinstance(value, list):
        raise ValueError(f"{path} must be an array")
    return value


def _require_string(value: object, path: str, *, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{path} must be a string")
    if not allow_empty and not value.strip():
        raise ValueError(f"{path} must not be empty")
    if _INVALID_XML_RE.search(value):
        raise ValueError(f"{path} contains characters that are invalid in XML")
    return value


def _require_bool(value: object, path: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{path} must be a boolean")
    return value


def _require_number(
    value: object,
    path: str,
    *,
    positive: bool = False,
    nonnegative: bool = False,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{path} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{path} must be a finite number")
    if positive and result <= 0:
        raise ValueError(f"{path} must be greater than 0")
    if nonnegative and result < 0:
        raise ValueError(f"{path} must be at least 0")
    return result


def _validate_paint(value: object, path: str, *, allow_none: bool = True) -> str:
    text = _require_string(value, path, allow_empty=False).strip()
    lowered = text.lower()
    if lowered == "none" and not allow_none:
        raise ValueError(f"{path} may not be 'none'")
    if "url(" in lowered or "javascript:" in lowered or not _PAINT_RE.fullmatch(text):
        raise ValueError(f"{path} is not a safe SVG paint value")
    return text


def _validate_dash(value: object, path: str) -> str:
    text = _require_string(value, path).strip()
    if text and not _DASH_RE.fullmatch(text):
        raise ValueError(f"{path} must be a numeric SVG dash pattern")
    return text


def _validate_opacity(value: object, path: str) -> None:
    number = _require_number(value, path)
    if not 0 <= number <= 1:
        raise ValueError(f"{path} must be between 0 and 1")


def _validate_all_xml_strings(value: object, path: str = "data") -> None:
    if isinstance(value, str):
        _require_string(value, path)
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} object keys must be strings")
            _validate_all_xml_strings(item, _path(path, key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _validate_all_xml_strings(item, _path(path, index))


def _validate_style_overrides(overrides: object) -> None:
    mapping = _require_mapping(overrides, "data.style_overrides")
    allowed = set(STYLE_PROFILES[1]) - {"name"}
    color_keys = {
        "background", "title_fill", "subtitle_fill", "node_fill", "node_stroke",
        "section_fill", "section_stroke", "section_label_fill", "section_sub_fill",
        "arrow_label_bg", "arrow_label_fill", "type_label_fill", "text_primary",
        "text_secondary", "text_muted", "legend_fill",
    }
    numeric_positive = {"title_size", "subtitle_size", "node_radius", "arrow_width", "type_label_size"}
    bool_keys = {"shadow", "title_divider", "section_upper"}
    for key, value in mapping.items():
        path = _path("data.style_overrides", key)
        if key not in allowed:
            raise ValueError(f"{path} is not an allowed style override")
        if key in color_keys:
            _validate_paint(value, path)
        elif key in numeric_positive:
            _require_number(value, path, positive=True)
        elif key == "arrow_label_opacity":
            _validate_opacity(value, path)
        elif key in bool_keys:
            _require_bool(value, path)
        elif key == "title_align":
            if _require_string(value, path) not in {"left", "center"}:
                raise ValueError(f"{path} must be 'left' or 'center'")
        elif key == "section_dash":
            _validate_dash(value, path)
        elif key == "font_family":
            text = _require_string(value, path, allow_empty=False)
            if not _SAFE_FONT_RE.fullmatch(text):
                raise ValueError(f"{path} contains unsafe CSS")
        elif key == "node_shadow":
            text = _require_string(value, path)
            allowed_shadows = {"", "url(#shadowSoft)", "url(#shadowGlass)"}
            if text not in allowed_shadows:
                raise ValueError(f"{path} must reference a built-in local filter")
        elif key == "arrow_colors":
            colors = _require_mapping(value, path)
            if not colors:
                raise ValueError(f"{path} must not be empty")
            for flow, color in colors.items():
                if flow not in MARKER_IDS:
                    raise ValueError(f"{_path(path, flow)} is not a supported flow")
                _validate_paint(color, _path(path, flow), allow_none=False)
        else:
            _require_string(value, path)


def _validate_tags(tags: object, path: str) -> None:
    for index, raw_tag in enumerate(_require_list(tags, path)):
        tag_path = _path(path, index)
        tag = _require_mapping(raw_tag, tag_path)
        _reject_unknown_fields(tag, {"label", "fill", "stroke", "text_fill"}, tag_path)
        if "label" in tag:
            _require_string(tag["label"], _path(tag_path, "label"))
        for field in ("fill", "stroke", "text_fill"):
            if field in tag:
                _validate_paint(tag[field], _path(tag_path, field))


def _validate_entity_attributes(attributes: object, path: str) -> None:
    for index, raw_attribute in enumerate(_require_list(attributes, path)):
        item_path = _path(path, index)
        if isinstance(raw_attribute, str):
            _require_string(raw_attribute, item_path)
            continue
        attribute = _require_mapping(raw_attribute, item_path)
        _reject_unknown_fields(attribute, {"name", "label", "type", "key", "pk", "fk"}, item_path)
        if not any(field in attribute for field in ("name", "label")):
            raise ValueError(f"{item_path} requires 'name' or 'label'")
        for field in ("name", "label", "type", "key"):
            if field in attribute:
                _require_string(attribute[field], _path(item_path, field))
        for field in ("pk", "fk"):
            if field in attribute:
                _require_bool(attribute[field], _path(item_path, field))


def _validate_nodes(
    nodes: object,
    *,
    require_positions: bool = True,
    allow_semantic_kinds: bool = False,
) -> Tuple[List[Dict[str, object]], Set[str]]:
    result: List[Dict[str, object]] = []
    node_ids: Set[str] = set()
    for index, raw_node in enumerate(_require_list(nodes, "data.nodes")):
        path = _path("data.nodes", index)
        node = _require_mapping(raw_node, path)
        _reject_unknown_fields(node, NODE_FIELDS, path)
        if "id" not in node:
            raise ValueError(f"{path}.id is required")
        node_id = _require_string(node["id"], _path(path, "id"), allow_empty=False).strip()
        if not _SAFE_ID_RE.fullmatch(node_id):
            raise ValueError(f"{path}.id must be a safe identifier")
        if node_id in node_ids:
            raise ValueError(f"{path}.id duplicates node id: {node_id}")
        node_ids.add(node_id)
        kind_value = node.get("kind", node.get("shape", "rect"))
        kind = _require_string(kind_value, _path(path, "kind"), allow_empty=False).strip()
        semantic_kind_aliases = {
            "start", "end", "action", "task", "decision", "condition", "gateway", "exclusion"
        }
        if kind not in SUPPORTED_NODE_KINDS and not (allow_semantic_kinds and kind in semantic_kind_aliases):
            raise ValueError(f"{path}.kind has unsupported value: {kind}")
        if require_positions and "x" not in node:
            raise ValueError(f"{path}.x is required")
        if "x" in node:
            _require_number(node["x"], _path(path, "x"))
        auto_place = node.get("auto_place", False)
        if "auto_place" in node:
            _require_bool(auto_place, _path(path, "auto_place"))
        if require_positions and "y" not in node and not auto_place:
            raise ValueError(f"{path}.y is required unless auto_place is true")
        if "y" in node:
            _require_number(node["y"], _path(path, "y"))
        for field in ("width", "height", "r"):
            if field in node:
                _require_number(node[field], _path(path, field), positive=True)
        for field in ("rx", "offset_y"):
            if field in node:
                _require_number(node[field], _path(path, field), nonnegative=(field == "rx"))
        for field in ("stroke_width",):
            if field in node:
                _require_number(node[field], _path(path, field), positive=True)
        for field in ("label", "sublabel", "type_label"):
            if field in node:
                _require_string(node[field], _path(path, field))
        for field in ("name", "title", "semantic_type", "type", "side"):
            if field in node:
                _require_string(node[field], _path(path, field))
        if "layout" in node:
            layout = _require_mapping(node["layout"], _path(path, "layout"))
            _reject_unknown_fields(layout, {"auto"}, _path(path, "layout"))
            if "auto" in layout:
                _require_bool(layout["auto"], _path(_path(path, "layout"), "auto"))
        for field in (
            "fill", "stroke", "accent_fill", "header_fill", "icon_fill", "icon_stroke",
            "line_stroke", "body_fill", "prompt_fill",
        ):
            if field in node:
                _validate_paint(node[field], _path(path, field))
        for field in ("flat",):
            if field in node:
                _require_bool(node[field], _path(path, field))
        if "filter" in node:
            filter_id = _require_string(node["filter"], _path(path, "filter"), allow_empty=False)
            if filter_id not in SAFE_FILTER_IDS:
                raise ValueError(f"{path}.filter must reference a built-in local filter")
        if "glow" in node:
            glow = _require_string(node["glow"], _path(path, "glow"), allow_empty=False)
            if glow not in {"blue", "purple", "green", "orange"}:
                raise ValueError(f"{path}.glow is unsupported")
        if "header_dots" in node:
            dots = _require_list(node["header_dots"], _path(path, "header_dots"))
            for dot_index, color in enumerate(dots):
                _validate_paint(color, _path(_path(path, "header_dots"), dot_index))
        if "tags" in node:
            _validate_tags(node["tags"], _path(path, "tags"))
        if "attributes" in node:
            _validate_entity_attributes(node["attributes"], _path(path, "attributes"))
        if "top_width_ratio" in node:
            twr = _require_number(node["top_width_ratio"], _path(path, "top_width_ratio"), nonnegative=True)
            if twr > 1.0:
                raise ValueError(f"{_path(path, 'top_width_ratio')} must be between 0 and 1")
        if "progress" in node:
            prog = _require_number(node["progress"], _path(path, "progress"), nonnegative=True)
            if prog > 100.0:
                raise ValueError(f"{_path(path, 'progress')} must be between 0 and 100")
        if "fill_opacity" in node:
            _validate_opacity(node["fill_opacity"], _path(path, "fill_opacity"))
        if "text_anchor" in node:
            ta = _require_string(node["text_anchor"], _path(path, "text_anchor"), allow_empty=False).lower()
            if ta not in {"start", "middle", "end"}:
                raise ValueError(f"{_path(path, 'text_anchor')} must be start, middle, or end")
        if "points" in node:
            pts = _require_list(node["points"], _path(path, "points"))
            for pt_idx, raw_pt in enumerate(pts):
                pt_path = _path(_path(path, "points"), pt_idx)
                pt = _require_list(raw_pt, pt_path)
                if len(pt) != 2:
                    raise ValueError(f"{pt_path} must contain exactly [rx, ry]")
                _require_number(pt[0], _path(pt_path, 0))
                _require_number(pt[1], _path(pt_path, 1))
        result.append(node)
    return result, node_ids


def _validate_containers(containers: object) -> List[Dict[str, object]]:
    result: List[Dict[str, object]] = []
    container_ids: Set[str] = set()
    for index, raw_container in enumerate(_require_list(containers, "data.containers")):
        path = _path("data.containers", index)
        container = _require_mapping(raw_container, path)
        _reject_unknown_fields(container, CONTAINER_FIELDS, path)
        if "id" in container:
            container_id = _require_string(container["id"], _path(path, "id"), allow_empty=False)
            if container_id != container_id.strip():
                raise ValueError(f"{path}.id must not contain surrounding whitespace")
            if not _SAFE_ID_RE.fullmatch(container_id):
                raise ValueError(f"{path}.id must be a safe identifier")
            if container_id in container_ids:
                raise ValueError(f"{path}.id duplicates container id: {container_id}")
            container_ids.add(container_id)
        if "name" in container:
            _require_string(container["name"], _path(path, "name"), allow_empty=False)
        if "kind" in container:
            kind = _require_string(container["kind"], _path(path, "kind"), allow_empty=False)
            if kind not in {"container", "group", "section", "swimlane", "layer"}:
                raise ValueError(f"{path}.kind has unsupported value: {kind}")
        for field in ("x", "y", "width", "height"):
            if field not in container:
                raise ValueError(f"{path}.{field} is required")
            _require_number(
                container[field], _path(path, field), positive=field in {"width", "height"}
            )
        for field in ("rx", "header_height", "side_label_size"):
            if field in container:
                _require_number(container[field], _path(path, field), nonnegative=True)
        if "layout_padding" in container:
            _require_number(container["layout_padding"], _path(path, "layout_padding"), positive=True)
        for field in ("side_label_x", "side_label_y"):
            if field in container:
                _require_number(container[field], _path(path, field))
        for field in (
            "label", "subtitle", "side_label", "header_text", "header_prefix",
            "header_separator",
        ):
            if field in container:
                _require_string(container[field], _path(path, field))
        if "side_label_weight" in container:
            weight = _require_string(container["side_label_weight"], _path(path, "side_label_weight"))
            if weight not in {"normal", "bold", "bolder", "lighter", "100", "200", "300", "400", "500", "600", "700", "800", "900"}:
                raise ValueError(f"{path}.side_label_weight is invalid")
        for field in ("fill", "stroke", "side_label_fill"):
            if field in container:
                _validate_paint(container[field], _path(path, field))
        if "stroke_dasharray" in container:
            _validate_dash(container["stroke_dasharray"], _path(path, "stroke_dasharray"))
        if "side_label_anchor" in container:
            anchor = _require_string(container["side_label_anchor"], _path(path, "side_label_anchor"))
            if anchor not in {"start", "middle", "end"}:
                raise ValueError(f"{path}.side_label_anchor is invalid")
        if "preserve_case" in container:
            _require_bool(container["preserve_case"], _path(path, "preserve_case"))
        result.append(container)
    return result


def _validate_container_references(
    containers: Sequence[Dict[str, object]],
    nodes: Sequence[Dict[str, object]],
) -> None:
    id_index: Dict[str, int] = {}
    alias_index: Dict[str, Set[int]] = {}
    for index, container in enumerate(containers):
        if "id" in container:
            container_id = str(container["id"])
            id_index[container_id] = index
        for field in ("id", "name", "label"):
            raw = container.get(field)
            if raw is None or not str(raw).strip():
                continue
            alias_index.setdefault(str(raw), set()).add(index)

    for node_index, node in enumerate(nodes):
        node_path = _path("data.nodes", node_index)
        resolved: List[Tuple[str, int]] = []
        if "container_id" in node:
            path = _path(node_path, "container_id")
            reference = _require_string(node["container_id"], path, allow_empty=False)
            if reference != reference.strip():
                raise ValueError(f"{path} must not contain surrounding whitespace")
            if not _SAFE_ID_RE.fullmatch(reference):
                raise ValueError(f"{path} must be a safe container identifier")
            target = id_index.get(reference)
            if target is None:
                raise ValueError(f"{path} references unknown container id: {reference}")
            resolved.append(("container_id", target))
        for field in ("container", "parent", "group"):
            if field not in node:
                continue
            path = _path(node_path, field)
            reference = _require_string(node[field], path, allow_empty=False)
            matches = alias_index.get(reference, set())
            if not matches:
                raise ValueError(f"{path} references unknown container: {reference}")
            if len(matches) > 1:
                raise ValueError(f"{path} is ambiguous across multiple containers: {reference}")
            resolved.append((field, next(iter(matches))))
        if resolved and len({target for _, target in resolved}) > 1:
            fields = ", ".join(field for field, _ in resolved)
            raise ValueError(f"{node_path} has conflicting container references: {fields}")


def _validate_layout_config(value: object, path: str = "data.layout") -> Dict[str, object]:
    layout = _require_mapping(value, path)
    allowed_layout = {
        "auto", "horizontal_gap", "vertical_gap", "minimum_gap", "direction",
        "preserve_aspect", "preserve_route_hints",
    }
    _reject_unknown_fields(layout, allowed_layout, path)
    for field in ("auto", "preserve_aspect", "preserve_route_hints"):
        if field in layout:
            _require_bool(layout[field], _path(path, field))
    for field in ("horizontal_gap", "vertical_gap", "minimum_gap"):
        if field in layout:
            _require_number(layout[field], _path(path, field), positive=True)
    if "direction" in layout:
        direction = _require_string(layout["direction"], _path(path, "direction"), allow_empty=False)
        if direction not in {"TB", "LR"}:
            raise ValueError(f"{path}.direction must be 'TB' or 'LR'")
    return layout


def _validate_arrows(arrows: object, node_ids: Set[str]) -> List[Dict[str, object]]:
    result: List[Dict[str, object]] = []
    for index, raw_arrow in enumerate(_require_list(arrows, "data.arrows")):
        path = _path("data.arrows", index)
        arrow = _require_mapping(raw_arrow, path)
        _reject_unknown_fields(arrow, ARROW_FIELDS, path)
        for endpoint, coord_x, coord_y in (("source", "x1", "y1"), ("target", "x2", "y2")):
            if endpoint in arrow:
                node_id = _require_string(arrow[endpoint], _path(path, endpoint), allow_empty=False).strip()
                if node_id not in node_ids:
                    raise ValueError(f"{path}.{endpoint} references unknown node: {node_id}")
            else:
                for coordinate in (coord_x, coord_y):
                    if coordinate not in arrow:
                        raise ValueError(f"{path} requires {endpoint} or both {coord_x}/{coord_y}")
                    _require_number(arrow[coordinate], _path(path, coordinate))
        for field, endpoint in (("source_port", "source"), ("target_port", "target")):
            if field in arrow:
                if endpoint not in arrow:
                    raise ValueError(f"{path}.{field} requires a node {endpoint}")
                port = _require_string(arrow[field], _path(path, field), allow_empty=False).lower()
                if port not in SUPPORTED_PORTS:
                    raise ValueError(f"{path}.{field} has unsupported port: {port}")
        if "flow" in arrow:
            flow = _require_string(arrow["flow"], _path(path, "flow"), allow_empty=False).lower()
            if flow not in FLOW_ALIASES:
                raise ValueError(f"{path}.flow has unsupported value: {flow}")
        for field in ("label",):
            if field in arrow:
                _require_string(arrow[field], _path(path, field))
        for field in (
            "semantic_source", "semantic_target", "semantic_type", "sequence_message_type",
            "participant", "event", "from_cardinality", "to_cardinality", "type",
        ):
            if field in arrow:
                _require_string(arrow[field], _path(path, field))
        for field in (
            "x1", "y1", "x2", "y2", "routing_padding", "port_clearance", "stroke_width",
            "label_dx", "label_dy",
        ):
            if field in arrow:
                _require_number(
                    arrow[field], _path(path, field), positive=field in {"routing_padding", "port_clearance", "stroke_width"}
                )
        for field in ("dashed", "marker_end"):
            if field in arrow:
                _require_bool(arrow[field], _path(path, field))
        if "opacity" in arrow:
            _validate_opacity(arrow["opacity"], _path(path, "opacity"))
        if "color" in arrow:
            _validate_paint(arrow["color"], _path(path, "color"), allow_none=False)
        if "stroke_dasharray" in arrow:
            _validate_dash(arrow["stroke_dasharray"], _path(path, "stroke_dasharray"))
        if "marker" in arrow:
            marker = _require_string(arrow["marker"], _path(path, "marker"), allow_empty=False)
            if marker not in SAFE_MARKER_IDS:
                raise ValueError(f"{path}.marker must reference a built-in local marker")
        if "marker_start" in arrow and not isinstance(arrow["marker_start"], bool):
            ms = _require_string(arrow["marker_start"], _path(path, "marker_start"), allow_empty=False)
            if ms not in SAFE_MARKER_IDS:
                raise ValueError(f"{path}.marker_start must be boolean or reference a built-in local marker")
        if "curve" in arrow:
            curve_val = _require_string(arrow["curve"], _path(path, "curve"), allow_empty=False).lower()
            if curve_val not in {"orthogonal", "bezier", "polyline"}:
                raise ValueError(f"{path}.curve must be orthogonal, bezier, or polyline")
        if "label_style" in arrow:
            label_style = _require_string(arrow["label_style"], _path(path, "label_style"))
            if label_style not in {"badge", "offset"}:
                raise ValueError(f"{path}.label_style is invalid")
        for field in ("corridor_x", "corridor_y"):
            if field in arrow:
                values = _require_list(arrow[field], _path(path, field))
                for value_index, value in enumerate(values):
                    _require_number(value, _path(_path(path, field), value_index))
        if "route_points" in arrow:
            points = _require_list(arrow["route_points"], _path(path, "route_points"))
            for point_index, raw_point in enumerate(points):
                point_path = _path(_path(path, "route_points"), point_index)
                point = _require_list(raw_point, point_path)
                if len(point) != 2:
                    raise ValueError(f"{point_path} must contain exactly [x, y]")
                _require_number(point[0], _path(point_path, 0))
                _require_number(point[1], _path(point_path, 1))
        result.append(arrow)
    return result


def _validate_legend(legend: object) -> None:
    for index, raw_item in enumerate(_require_list(legend, "data.legend")):
        path = _path("data.legend", index)
        item = _require_mapping(raw_item, path)
        _reject_unknown_fields(item, {"label", "flow", "color", "dashed", "stroke_dasharray"}, path)
        if "label" in item:
            _require_string(item["label"], _path(path, "label"))
        if "flow" in item:
            flow = _require_string(item["flow"], _path(path, "flow"), allow_empty=False).lower()
            if flow not in FLOW_ALIASES:
                raise ValueError(f"{path}.flow has unsupported value: {flow}")
        if "color" in item:
            _validate_paint(item["color"], _path(path, "color"), allow_none=False)
        if "dashed" in item:
            _require_bool(item["dashed"], _path(path, "dashed"))
        if "stroke_dasharray" in item:
            _validate_dash(item["stroke_dasharray"], _path(path, "stroke_dasharray"))


def _validate_blueprint_block(block: object) -> None:
    mapping = _require_mapping(block, "data.blueprint_title_block")
    _reject_unknown_fields(
        mapping,
        {
            "x", "y", "width", "height", "title", "subtitle", "left_caption",
            "center_caption", "right_caption", "stroke", "fill", "title_fill",
            "subtitle_fill", "muted_fill",
        },
        "data.blueprint_title_block",
    )
    for field in ("x", "y"):
        if field in mapping:
            _require_number(mapping[field], _path("data.blueprint_title_block", field))
    for field in ("width", "height"):
        if field in mapping:
            _require_number(mapping[field], _path("data.blueprint_title_block", field), positive=True)
    for field in ("title", "subtitle", "left_caption", "center_caption", "right_caption"):
        if field in mapping:
            _require_string(mapping[field], _path("data.blueprint_title_block", field))
    for field in ("stroke", "fill", "title_fill", "subtitle_fill", "muted_fill"):
        if field in mapping:
            _validate_paint(mapping[field], _path("data.blueprint_title_block", field))


def validate_diagram_data(template_type: str, data: object) -> Dict[str, object]:
    if template_type not in SUPPORTED_TEMPLATE_TYPES:
        raise ValueError(f"Unsupported template type: {template_type}")
    mapping = _require_mapping(data, "data")
    _reject_unknown_fields(mapping, TOP_LEVEL_FIELDS, "data")
    _validate_all_xml_strings(mapping)
    if "template_type" in mapping:
        declared = _require_string(mapping["template_type"], "data.template_type", allow_empty=False)
        if declared not in SUPPORTED_TEMPLATE_TYPES:
            raise ValueError(f"data.template_type has unsupported value: {declared}")
    if "profile" in mapping:
        prof = _require_string(mapping["profile"], "data.profile", allow_empty=False).strip().lower()
        if prof not in SUPPORTED_PROFILES:
            raise ValueError(f"data.profile has unsupported value: {mapping['profile']}")
        mapping["profile"] = prof
    for bfield in ("show_header", "scoped_ids"):
        if bfield in mapping:
            _require_bool(mapping[bfield], _path("data", bfield))
    if "rounded_elbows" in mapping and not isinstance(mapping["rounded_elbows"], bool):
        _require_number(mapping["rounded_elbows"], "data.rounded_elbows", nonnegative=True)
    if "panel_label" in mapping:
        _require_string(mapping["panel_label"], "data.panel_label")
    parse_style(mapping.get("style"))
    for field in ("title", "subtitle", "description", "footer", "meta_left", "meta_center", "meta_right"):
        if field in mapping:
            _require_string(mapping[field], _path("data", field))
    for field in ("width", "height"):
        if field in mapping:
            _require_number(mapping[field], _path("data", field), positive=True)
    for field in ("legend_x", "legend_y", "footer_x", "footer_y"):
        if field in mapping:
            _require_number(mapping[field], _path("data", field))
    if "meta_size" in mapping:
        _require_number(mapping["meta_size"], "data.meta_size", positive=True)
    for field in ("meta_fill", "legend_box_fill"):
        if field in mapping:
            _validate_paint(mapping[field], _path("data", field))
    if "legend_box_opacity" in mapping:
        _validate_opacity(mapping["legend_box_opacity"], "data.legend_box_opacity")
    if "legend_box" in mapping:
        _require_bool(mapping["legend_box"], "data.legend_box")
    if "viewBox" in mapping:
        text = _require_string(mapping["viewBox"], "data.viewBox", allow_empty=False).strip()
        match = re.fullmatch(r"0(?:\.0+)?\s+0(?:\.0+)?\s+([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)", text)
        if not match or float(match.group(1)) <= 0 or float(match.group(2)) <= 0:
            raise ValueError("data.viewBox must be '0 0 <positive-width> <positive-height>'")
    if "legend_position" in mapping:
        position = _require_string(mapping["legend_position"], "data.legend_position")
        if position not in {"top-left", "top-right", "bottom-left", "bottom-right"}:
            raise ValueError("data.legend_position is invalid")
    if "footer_position" in mapping:
        position = _require_string(mapping["footer_position"], "data.footer_position")
        if position not in {"bottom-left", "bottom-right"}:
            raise ValueError("data.footer_position is invalid")
    if "window_controls" in mapping:
        controls = mapping["window_controls"]
        if not isinstance(controls, bool):
            for index, color in enumerate(_require_list(controls, "data.window_controls")):
                _validate_paint(color, _path("data.window_controls", index), allow_none=False)
    if "style_overrides" in mapping:
        _validate_style_overrides(mapping["style_overrides"])
    containers = _validate_containers(mapping.get("containers", []))
    nodes, node_ids = _validate_nodes(mapping.get("nodes", []))
    _validate_container_references(containers, nodes)
    arrows = _validate_arrows(mapping.get("arrows", []), node_ids)
    _validate_legend(mapping.get("legend", []))
    if "blueprint_title_block" in mapping:
        _validate_blueprint_block(mapping["blueprint_title_block"])
    if "layout" in mapping:
        if template_type == "mind-map" and isinstance(mapping["layout"], str):
            if mapping["layout"].strip().lower() not in {"balanced", "right"}:
                raise ValueError("data.layout for mind-map must be 'balanced' or 'right'")
        else:
            _validate_layout_config(mapping["layout"])
    if "_layout_stats" in mapping:
        _require_mapping(mapping["_layout_stats"], "data._layout_stats")
    if "_renderer_prepared" in mapping:
        _require_bool(mapping["_renderer_prepared"], "data._renderer_prepared")
    # Retain object identity for downstream rendering while making validated defaults explicit.
    mapping["containers"] = containers
    mapping["nodes"] = nodes
    mapping["arrows"] = arrows
    mapping.setdefault("legend", [])
    return mapping


def _prevalidate_reserved_fields(value: object, path: str = "data") -> None:
    """Reject security/topology control fields before helpers can normalize them."""
    if isinstance(value, dict):
        for key, item in value.items():
            item_path = _path(path, key)
            if key in {"source_port", "target_port"}:
                port = _require_string(item, item_path, allow_empty=False).lower()
                if port not in SUPPORTED_PORTS:
                    raise ValueError(f"{item_path} has unsupported port: {port}")
            elif key in {"marker_end", "dashed", "auto_place"}:
                _require_bool(item, item_path)
            _prevalidate_reserved_fields(item, item_path)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _prevalidate_reserved_fields(item, _path(path, index))


def prevalidate_untrusted_input(template_type: str, data: object) -> Dict[str, object]:
    """Validate raw controls before semantic/layout modules can rewrite them.

    Semantic inputs may legitimately omit rendered coordinates, so the complete
    renderer schema is applied after preparation. This pass still ensures that
    malformed numbers, duplicate IDs, dangling generic edges, unsafe styles,
    and invalid ports cannot be silently repaired by a helper module.
    """
    if template_type not in SUPPORTED_TEMPLATE_TYPES:
        raise ValueError(f"Unsupported template type: {template_type}")
    mapping = _require_mapping(data, "data")
    _validate_all_xml_strings(mapping)
    _prevalidate_reserved_fields(mapping)
    if "profile" in mapping:
        prof = _require_string(mapping["profile"], "data.profile", allow_empty=False).strip().lower()
        if prof not in SUPPORTED_PROFILES:
            raise ValueError(f"data.profile has unsupported value: {mapping['profile']}")
    for bfield in ("show_header", "scoped_ids"):
        if bfield in mapping:
            _require_bool(mapping[bfield], _path("data", bfield))
    if "rounded_elbows" in mapping and not isinstance(mapping["rounded_elbows"], bool):
        _require_number(mapping["rounded_elbows"], "data.rounded_elbows", nonnegative=True)
    if "panel_label" in mapping:
        _require_string(mapping["panel_label"], "data.panel_label")
    parse_style(mapping.get("style"))
    for field in ("width", "height"):
        if field in mapping:
            _require_number(mapping[field], _path("data", field), positive=True)
    if "viewBox" in mapping:
        text = _require_string(mapping["viewBox"], "data.viewBox", allow_empty=False).strip()
        match = re.fullmatch(r"0(?:\.0+)?\s+0(?:\.0+)?\s+([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)", text)
        if not match or float(match.group(1)) <= 0 or float(match.group(2)) <= 0:
            raise ValueError("data.viewBox must be '0 0 <positive-width> <positive-height>'")
    if "style_overrides" in mapping:
        _validate_style_overrides(mapping["style_overrides"])
    if "layout" in mapping:
        if template_type == "mind-map" and isinstance(mapping["layout"], str):
            if mapping["layout"].strip().lower() not in {"balanced", "right"}:
                raise ValueError("data.layout for mind-map must be 'balanced' or 'right'")
        else:
            _validate_layout_config(mapping["layout"])
    containers: List[Dict[str, object]] = []
    if "containers" in mapping:
        containers = _validate_containers(mapping["containers"])
    node_ids: Set[str] = set()
    nodes: List[Dict[str, object]] = []
    if "nodes" in mapping:
        nodes, node_ids = _validate_nodes(
            mapping["nodes"], require_positions=False, allow_semantic_kinds=True
        )
        _validate_container_references(containers, nodes)
    if "arrows" in mapping:
        raw_arrows = _require_list(mapping["arrows"], "data.arrows")
        generic_edges = bool(node_ids) and all(
            isinstance(arrow, dict)
            and ("source" in arrow or ("x1" in arrow and "y1" in arrow))
            and ("target" in arrow or ("x2" in arrow and "y2" in arrow))
            for arrow in raw_arrows
        )
        if generic_edges or not raw_arrows:
            _validate_arrows(raw_arrows, node_ids)
        else:
            # Semantic relation arrays may use from/to; validate the shared
            # render controls now and let the semantic module validate ends.
            for index, raw_arrow in enumerate(raw_arrows):
                path = _path("data.arrows", index)
                arrow = _require_mapping(raw_arrow, path)
                for field in ("x1", "y1", "x2", "y2", "label_dx", "label_dy"):
                    if field in arrow:
                        _require_number(arrow[field], _path(path, field))
                if "flow" in arrow:
                    flow = _require_string(arrow["flow"], _path(path, "flow"), allow_empty=False).lower()
                    if flow not in FLOW_ALIASES:
                        raise ValueError(f"{path}.flow has unsupported value: {flow}")
                if "color" in arrow:
                    _validate_paint(arrow["color"], _path(path, "color"), allow_none=False)
                if "marker" in arrow:
                    marker = _require_string(arrow["marker"], _path(path, "marker"), allow_empty=False)
                    if marker not in SAFE_MARKER_IDS:
                        raise ValueError(f"{path}.marker must reference a built-in local marker")
                if "marker_start" in arrow and not isinstance(arrow["marker_start"], bool):
                    ms = _require_string(arrow["marker_start"], _path(path, "marker_start"), allow_empty=False)
                    if ms not in SAFE_MARKER_IDS:
                        raise ValueError(f"{path}.marker_start must be boolean or reference a built-in local marker")
                if "curve" in arrow:
                    curve_val = _require_string(arrow["curve"], _path(path, "curve"), allow_empty=False).lower()
                    if curve_val not in {"orthogonal", "bezier", "polyline"}:
                        raise ValueError(f"{path}.curve must be orthogonal, bezier, or polyline")
                if "route_points" in arrow:
                    for point_index, raw_point in enumerate(
                        _require_list(arrow["route_points"], _path(path, "route_points"))
                    ):
                        point_path = _path(_path(path, "route_points"), point_index)
                        point = _require_list(raw_point, point_path)
                        if len(point) != 2:
                            raise ValueError(f"{point_path} must contain exactly [x, y]")
                        _require_number(point[0], _path(point_path, 0))
                        _require_number(point[1], _path(point_path, 1))
    return mapping


def _load_optional_module(filename: str, module_name: str) -> Optional[ModuleType]:
    path = os.path.join(SCRIPT_DIR, filename)
    if not os.path.exists(path):
        return None
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Unable to load optional module: {filename}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        sys.modules.pop(module_name, None)
        raise ValueError(f"Failed to load {filename}: {exc}") from exc
    return module


def prepare_diagram_data(template_type: str, data: object) -> Dict[str, object]:
    if template_type not in SUPPORTED_TEMPLATE_TYPES:
        raise ValueError(f"Unsupported template type: {template_type}")
    prepared = copy.deepcopy(prevalidate_untrusted_input(template_type, data))
    raw_nodes = prepared.get("nodes", [])
    already_prepared = (
        (prepared.get("_renderer_prepared") is True or isinstance(prepared.get("_layout_stats"), dict))
        and isinstance(raw_nodes, list)
        and all(isinstance(node, dict) and "x" in node and "y" in node for node in raw_nodes)
    )
    if already_prepared:
        # Preparation flags only suppress duplicate semantic/layout transforms;
        # they never bypass the strict schema, topology, or security validation.
        return validate_diagram_data(template_type, prepared)
    semantic_module = _load_optional_module("semantic_diagrams.py", "technical_diagram_semantics")
    if semantic_module is not None and template_type not in {"class"}:
        prepare = getattr(semantic_module, "prepare_diagram", None)
        if not callable(prepare):
            raise ValueError("semantic_diagrams.py must define prepare_diagram(template_type, data)")
        try:
            prepared = prepare(template_type, prepared)
        except Exception as exc:
            raise ValueError(f"Semantic diagram preparation failed: {exc}") from exc
        prepared = _require_mapping(prepared, "semantic_diagrams.prepare_diagram result")
    layout_module = _load_optional_module("layout_engine.py", "technical_diagram_layout")
    if layout_module is not None:
        apply_layout = getattr(layout_module, "apply_auto_layout", None)
        if not callable(apply_layout):
            raise ValueError("layout_engine.py must define apply_auto_layout(data, template_type)")
        try:
            prepared = apply_layout(prepared, template_type)
        except Exception as exc:
            raise ValueError(f"Automatic layout failed: {exc}") from exc
        prepared = _require_mapping(prepared, "layout_engine.apply_auto_layout result")
    return validate_diagram_data(template_type, prepared)


def style_value(style: Dict[str, object], key: str) -> object:
    return style[key]


def to_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_text(value: object) -> str:
    return escape(str(value)) if value is not None else ""


def _plain_visible_text(text: object) -> str:
    return _RICH_SCRIPT_RE.sub(r"\2", str(text or ""))


def _measure_text_px(text: object, font_size: float = 18.0) -> float:
    size = max(1.0, float(font_size))
    raw = str(text or "").replace("\\n", "\n")
    widest = 0.0
    for raw_line in raw.split("\n"):
        # Discount subscript/superscript runs to 75% width
        plain_runs = _RICH_SCRIPT_RE.split(raw_line)
        line_w = 0.0
        idx = 0
        while idx < len(plain_runs):
            segment = plain_runs[idx]
            scale = 1.0
            if idx % 3 == 1:
                idx += 1
                if idx >= len(plain_runs):
                    break
                segment = plain_runs[idx]
                scale = 0.75
            for ch in segment:
                if unicodedata.combining(ch):
                    continue
                if ch.isspace():
                    factor = 0.34
                else:
                    ea = unicodedata.east_asian_width(ch)
                    if ea in {"W", "F"}:
                        factor = 1.0
                    elif ea == "A":
                        factor = 0.78
                    elif ch in "MW@#%&":
                        factor = 0.82
                    elif ch in "ilI1|!.,:;'`":
                        factor = 0.34
                    elif ch.isupper():
                        factor = 0.66
                    else:
                        factor = 0.58
                line_w += factor * size * scale
            idx += 1
        widest = max(widest, line_w)
    return round(widest, 2)


def _wrap_for_box(text: str, max_width: float, font_size: float, max_lines: int = 3) -> List[str]:
    raw = str(text or "").replace("\\n", "\n")
    paragraphs = raw.split("\n")
    if len(paragraphs) > 1:
        return paragraphs
    single = paragraphs[0].strip()
    if not single or _measure_text_px(single, font_size) <= max_width:
        return [single]
    tokens = re.findall(r"[A-Za-z0-9_]+(?:[-./:][A-Za-z0-9_]+)*|\s+|.", single)
    lines: List[str] = []
    cur = ""
    for tok in tokens:
        if tok.isspace():
            if cur and not cur.endswith(" "):
                cur += " "
            continue
        cand = (cur + tok).rstrip()
        if not cur or _measure_text_px(cand, font_size) <= max_width:
            cur = cand
        else:
            lines.append(cur.strip())
            cur = tok
    if cur.strip():
        lines.append(cur.strip())
    if len(lines) > max_lines:
        kept = lines[: max_lines - 1]
        kept.append(" ".join(lines[max_lines - 1 :]))
        lines = kept
    return lines or [single]


def _format_rich_inline(line: str) -> str:
    if not _RICH_SCRIPT_RE.search(line):
        return normalize_text(line)
    parts: List[str] = []
    last = 0
    for match in _RICH_SCRIPT_RE.finditer(line):
        if match.start() > last:
            parts.append(normalize_text(line[last : match.start()]))
        shift = "sub" if match.group(1) == "_" else "super"
        parts.append(f'<tspan baseline-shift="{shift}" font-size="75%">{normalize_text(match.group(2))}</tspan>')
        last = match.end()
    if last < len(line):
        parts.append(normalize_text(line[last:]))
    return "".join(parts)


def render_multiline_text(
    text: str,
    x: float,
    y: float,
    text_anchor: str,
    cls: str,
    dy: float = 14,
    *,
    font_size_override: Optional[float] = None,
) -> str:
    raw_str = str(text)
    if "\\n" in raw_str:
        lines = raw_str.split("\\n")
    else:
        lines = raw_str.split("\n")
    fs_attr = f' font-size="{round(font_size_override, 2)}px"' if font_size_override is not None else ""
    x_val = round(x, 2)
    if len(lines) <= 1:
        return f'  <text x="{x_val}" y="{round(y, 2)}" text-anchor="{text_anchor}" class="{cls}"{fs_attr}>{_format_rich_inline(lines[0])}</text>'

    y_start = round(y - (len(lines) - 1) * dy / 2, 2)
    parts = [f'  <text x="{x_val}" y="{y_start}" text-anchor="{text_anchor}" class="{cls}"{fs_attr}>']
    for i, line in enumerate(lines):
        step = round(dy, 2) if i > 0 else 0
        parts.append(f'    <tspan x="{x_val}" dy="{step}">{_format_rich_inline(line)}</tspan>')
    parts.append("  </text>")
    return "\n".join(parts)


# Style 8 is retained as a visual reference only. The validated generator does
# not implement it, so callers must select one of the supported styles 1-7.
_AI_AUTHORED_STYLES: Dict[int, str] = {8: "Style 8 (Dark Luxury)"}
_AI_AUTHORED_ALIASES: set = {"dark luxury", "dark-luxury"}
_AI_AUTHORED_MSG = (
    "{name} is reference-only and cannot currently be generated. "
    "Choose a supported style from 1-7."
)


def _unsupported_style_message(raw: object) -> str:
    return f"Unsupported style: {raw}. Choose a supported style from 1-7."


def parse_style(raw: object) -> Tuple[int, Dict[str, object]]:
    if raw is None:
        index = 1
    elif isinstance(raw, bool):
        raise ValueError(_unsupported_style_message(raw))
    elif isinstance(raw, int):
        index = raw
    elif not isinstance(raw, str):
        raise ValueError(_unsupported_style_message(raw))
    else:
        text = raw.strip().lower()
        if text.isdigit():
            index = int(text)
        else:
            if text in _AI_AUTHORED_ALIASES:
                raise ValueError(_AI_AUTHORED_MSG.format(name=_AI_AUTHORED_STYLES[8]))
            names = {profile["name"].lower(): key for key, profile in STYLE_PROFILES.items()}
            if text not in names:
                raise ValueError(_unsupported_style_message(raw))
            index = names[text]
    if index in _AI_AUTHORED_STYLES:
        raise ValueError(_AI_AUTHORED_MSG.format(name=_AI_AUTHORED_STYLES[index]))
    if index not in STYLE_PROFILES:
        raise ValueError(_unsupported_style_message(raw))
    return index, copy.deepcopy(STYLE_PROFILES[index])


def _apply_profile_style(profile_name: str, style: Dict[str, object]) -> Dict[str, object]:
    updated = copy.deepcopy(style)
    if profile_name == "web-slide":
        updated.update(
            {
                "name": "Web Slide (MWG 1.0)",
                "font_family": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI Variable Text', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei UI', 'Microsoft YaHei', sans-serif",
                "background": "none",
                "shadow": False,
                "title_align": "left",
                "title_fill": "var(--text-primary)",
                "title_size": 24,
                "subtitle_fill": "var(--text-secondary)",
                "subtitle_size": 15,
                "node_fill": "var(--svg-card)",
                "node_stroke": "var(--border-strong)",
                "node_radius": 8,
                "node_shadow": "",
                "section_fill": "var(--svg-surface)",
                "section_stroke": "var(--border-subtle)",
                "section_dash": "6 4",
                "section_label_fill": "var(--accent)",
                "section_sub_fill": "var(--text-muted)",
                "title_divider": False,
                "section_upper": True,
                "arrow_width": 2.0,
                "arrow_colors": {
                    "control": "var(--accent)",
                    "write": "var(--accent-indigo)",
                    "read": "var(--accent-secondary)",
                    "data": "var(--accent-indigo)",
                    "async": "var(--border-strong)",
                    "feedback": "var(--border-strong)",
                    "neutral": "var(--text-muted)",
                },
                "arrow_label_bg": "var(--svg-surface)",
                "arrow_label_opacity": 0.94,
                "arrow_label_fill": "var(--text-secondary)",
                "type_label_fill": "var(--text-muted)",
                "type_label_size": 14,
                "text_primary": "var(--text-primary)",
                "text_secondary": "var(--text-secondary)",
                "text_muted": "var(--text-muted)",
                "legend_fill": "var(--text-secondary)",
                "_node_title_size": 18,
                "_node_title_weight": 600,
                "_node_sub_size": 14,
                "_arrow_label_size": 14,
                "_legend_size": 14,
                "_section_size": 14,
                "_footnote_size": 14,
                "_elbow_radius": 8.0,
                "_marker_scale": "compact",
            }
        )
    elif profile_name in {"journal-single", "journal-double"}:
        updated.update(
            {
                "name": "Journal Publication",
                "font_family": "Arial, Helvetica, 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif",
                "background": "#ffffff",
                "shadow": False,
                "title_align": "left",
                "title_fill": "#0f172a",
                "title_size": 10.7,
                "subtitle_fill": "#334155",
                "subtitle_size": 8.7,
                "node_fill": "#ffffff",
                "node_stroke": "#334155",
                "node_radius": 2.5,
                "node_shadow": "",
                "section_fill": "#f8fafc",
                "section_stroke": "#64748b",
                "section_dash": "3.5 2.5",
                "section_label_fill": "#005EB8",
                "section_sub_fill": "#475569",
                "title_divider": False,
                "section_upper": True,
                "arrow_width": 1.0,
                "arrow_colors": {
                    "control": "#005EB8",
                    "write": "#165E54",
                    "read": "#307F91",
                    "data": "#8D7516",
                    "async": "#5E3F84",
                    "feedback": "#2C2870",
                    "neutral": "#475569",
                },
                "arrow_label_bg": "#ffffff",
                "arrow_label_opacity": 0.96,
                "arrow_label_fill": "#1e293b",
                "type_label_fill": "#475569",
                "type_label_size": 7.5,
                "text_primary": "#0f172a",
                "text_secondary": "#334155",
                "text_muted": "#475569",
                "legend_fill": "#1e293b",
                "_node_title_size": 9.3,
                "_node_title_weight": 600,
                "_node_sub_size": 8.0,
                "_arrow_label_size": 8.0,
                "_legend_size": 8.0,
                "_section_size": 8.0,
                "_footnote_size": 7.5,
                "_elbow_radius": 2.0,
                "_marker_scale": "journal",
            }
        )
    else:
        updated.setdefault("_node_title_size", 18)
        updated.setdefault("_node_title_weight", 700)
        updated.setdefault("_node_sub_size", 12)
        updated.setdefault("_arrow_label_size", 12)
        updated.setdefault("_legend_size", 12)
        updated.setdefault("_section_size", 13)
        updated.setdefault("_footnote_size", 12)
        updated.setdefault("_elbow_radius", 4.0)
        updated.setdefault("_marker_scale", "standard")
    return updated


def _sanitize_for_web_slide(data: Dict[str, object]) -> None:
    """Replace hardcoded colors with MWG 1.0 semantic CSS variables."""
    data.pop("window_controls", None)
    data.pop("blueprint_title_block", None)
    if "meta_fill" in data:
        data["meta_fill"] = "var(--text-muted)"
    if "legend_box_fill" in data:
        data["legend_box_fill"] = "var(--svg-elevated)"
    for container in data.get("containers", []):
        raw_fill = str(container.get("fill", "none")).strip().lower()
        container["fill"] = "none" if raw_fill in {"", "none", "transparent"} else "var(--svg-surface)"
        container["stroke"] = "var(--border-subtle)"
        if "side_label_fill" in container:
            container["side_label_fill"] = "var(--text-secondary)"
    for node in data.get("nodes", []):
        kind = str(node.get("kind", "rect"))
        node.pop("glow", None)
        node.pop("filter", None)
        is_accent = kind in {"double_rect", "hexagon", "cylinder", "data-store", "bar"}
        raw_fill = str(node.get("fill", "")).strip()
        raw_stroke = str(node.get("stroke", "")).strip()
        if kind == "polygon":
            if raw_fill.lower() == "none":
                node["fill"] = "none"
            elif not raw_fill.startswith("var(--"):
                node["fill"] = "var(--accent-soft)"
            if not raw_stroke.startswith("var(--"):
                node["stroke"] = "var(--accent)" if raw_fill.lower() != "none" else "var(--border-subtle)"
        elif kind == "label":
            node.pop("fill", None)
            node.pop("stroke", None)
        else:
            if not raw_fill.startswith("var(--"):
                node["fill"] = "var(--svg-elevated)" if is_accent else "var(--svg-card)"
            if not raw_stroke.startswith("var(--"):
                node["stroke"] = "var(--accent)" if is_accent else "var(--border-strong)"
        if kind == "bar" and not str(node.get("accent_fill", "")).startswith("var(--"):
            node["accent_fill"] = "var(--accent)"
        if kind == "terminal":
            node["header_fill"] = "var(--svg-elevated)"
            node["prompt_fill"] = "var(--accent)"
            node["header_dots"] = ["var(--text-muted)", "var(--accent-secondary)", "var(--accent)"]
        elif kind == "bot":
            node["body_fill"] = "var(--svg-elevated)"
            node["accent_fill"] = "var(--accent)"
        elif kind == "user_avatar":
            node["icon_fill"] = "var(--svg-elevated)"
            node["icon_stroke"] = "var(--accent)"
        elif kind in {"document", "folder"}:
            node["line_stroke"] = "var(--border-subtle)"
        for extra_key, token in (
            ("accent_fill", "var(--accent)"),
            ("header_fill", "var(--svg-elevated)"),
            ("prompt_fill", "var(--accent)"),
            ("line_stroke", "var(--border-subtle)"),
            ("icon_fill", "var(--svg-elevated)"),
            ("icon_stroke", "var(--accent)"),
            ("body_fill", "var(--svg-elevated)"),
        ):
            if extra_key in node:
                node[extra_key] = token
        if "header_dots" in node:
            node["header_dots"] = ["var(--text-muted)", "var(--accent-secondary)", "var(--accent)"]
        for tag in node.get("tags", []):
            tag["fill"] = "var(--svg-elevated)"
            tag["stroke"] = "var(--border-subtle)"
            tag["text_fill"] = "var(--accent)"
    for arrow in data.get("arrows", []):
        arrow.pop("color", None)
        flow = FLOW_ALIASES.get(str(arrow.get("flow", "control")).lower(), "control")
        if flow in {"async", "feedback"} and "dashed" not in arrow and "stroke_dasharray" not in arrow:
            arrow["dashed"] = True
    for item in data.get("legend", []):
        item.pop("color", None)


def _sanitize_for_journal(data: Dict[str, object], target_width: float) -> None:
    """Strip decorative chrome and proportionally rescale oversized explicit layouts to physical print width."""
    data.pop("window_controls", None)
    data.pop("blueprint_title_block", None)
    for node in data.get("nodes", []):
        node.pop("glow", None)
        node.pop("filter", None)
        if str(node.get("kind", "")) == "polygon" and str(node.get("fill", "")).lower() == "none":
            node["fill"] = "none"
        else:
            node.pop("fill", None)
        node.pop("stroke", None)
        for key in ("icon_fill", "body_fill", "header_fill", "line_stroke"):
            node.pop(key, None)
        if "stroke_width" in node:
            node["stroke_width"] = min(1.2, to_float(node["stroke_width"], 1.0))
        for tag in node.get("tags", []):
            tag["fill"] = "#f8fafc"
            tag["stroke"] = "#94a3b8"
            tag["text_fill"] = "#005EB8"
    for container in data.get("containers", []):
        raw_fill = str(container.get("fill", "none")).strip().lower()
        container["fill"] = "none" if raw_fill in {"", "none", "transparent"} else "#f8fafc"
        container["stroke"] = "#94a3b8"
        if "side_label_size" in container:
            container["side_label_size"] = 8.0
    for arrow in data.get("arrows", []):
        arrow.pop("color", None)
        flow = FLOW_ALIASES.get(str(arrow.get("flow", "control")).lower(), "control")
        if flow in {"async", "feedback"} and "dashed" not in arrow and "stroke_dasharray" not in arrow:
            arrow["dashed"] = True
        if "stroke_width" in arrow:
            arrow["stroke_width"] = min(1.1, to_float(arrow["stroke_width"], 1.0))
    for item in data.get("legend", []):
        item.pop("color", None)

    # Check if explicit geometry exceeds physical print column width (with safety margin for right-side routes/labels)
    vis_all = [visual_node_bounds(n, is_journal=True) for n in data.get("nodes", [])]
    max_x = max(
        [
            *(b[2] for b in vis_all),
            *(to_float(c.get("x")) + to_float(c.get("width", 100)) for c in data.get("containers", [])),
            *(pt[0] + 24.0 for a in data.get("arrows", []) for pt in a.get("route_points", [])),
            *(to_float(a.get("x1", 0)) for a in data.get("arrows", [])),
            *(to_float(a.get("x2", 0)) for a in data.get("arrows", [])),
            0.0,
        ]
    )
    usable_target = target_width - 28.0
    if max_x > usable_target:
        scale_x = usable_target / max_x
        scale_y = max(scale_x, min(0.56, scale_x * 1.62))
        for node in data.get("nodes", []):
            node["x"] = round(to_float(node.get("x")) * scale_x, 2)
            node["y"] = round(to_float(node.get("y")) * scale_y, 2)
            raw_w = to_float(node.get("width", 140)) * scale_x
            raw_h = to_float(node.get("height", 60)) * scale_y
            kind = str(node.get("kind", "rect"))
            if kind in {"initial", "final", "milestone"}:
                node["width"] = round(max(10.0, raw_w), 2)
                node["height"] = round(max(10.0, raw_h), 2)
                if "r" in node:
                    node["r"] = round(max(5.0, to_float(node["r"]) * scale_x), 2)
            else:
                if node.get("sublabel") and node.get("tags"):
                    min_h = 52.0
                elif node.get("sublabel") or node.get("type_label"):
                    min_h = 34.0
                else:
                    min_h = 24.0
                if kind == "entity" and node.get("attributes"):
                    min_h = max(min_h, 20.0 + len(node["attributes"]) * 11.5)
                max_node_w = max(44.0, usable_target - to_float(node["x"]))
                node["width"] = round(min(max_node_w, max(50.0, raw_w)), 2)
                node["height"] = round(max(min_h, raw_h), 2)
        for container in data.get("containers", []):
            for kx in ("x", "width", "side_label_x"):
                if kx in container:
                    container[kx] = round(to_float(container[kx]) * scale_x, 2)
            for ky in ("y", "height", "side_label_y", "header_height"):
                if ky in container:
                    container[ky] = round(to_float(container[ky]) * scale_y, 2)
        for arrow in data.get("arrows", []):
            for kx in ("x1", "x2", "label_dx", "routing_padding", "port_clearance"):
                if kx in arrow:
                    arrow[kx] = round(to_float(arrow[kx]) * scale_x, 2)
            for ky in ("y1", "y2", "label_dy"):
                if ky in arrow:
                    arrow[ky] = round(to_float(arrow[ky]) * scale_y, 2)
            if "route_points" in arrow:
                arrow["route_points"] = [
                    [round(to_float(pt[0]) * scale_x, 2), round(to_float(pt[1]) * scale_y, 2)]
                    for pt in arrow["route_points"]
                ]
            if "corridor_x" in arrow:
                arrow["corridor_x"] = [round(to_float(v) * scale_x, 2) for v in arrow["corridor_x"]]
            if "corridor_y" in arrow:
                arrow["corridor_y"] = [round(to_float(v) * scale_y, 2) for v in arrow["corridor_y"]]
        for kx in ("legend_x", "footer_x"):
            if kx in data:
                data[kx] = round(to_float(data[kx]) * scale_x, 2)
        for ky in ("legend_y", "footer_y"):
            if ky in data:
                data[ky] = round(to_float(data[ky]) * scale_y, 2)
        data["width"] = target_width
        if "height" in data:
            data["height"] = max(140.0, round(to_float(data["height"]) * scale_y, 2))
        data.pop("viewBox", None)


def parse_template_viewbox(template_type: str, profile_name: str = "standalone") -> Tuple[float, float]:
    if profile_name in JOURNAL_CANVAS_PX:
        w = JOURNAL_CANVAS_PX[profile_name]
        return (w, round(w * 0.68, 1))
    if profile_name == "web-slide":
        return (1120.0, 580.0)
    template_path = os.path.join(TEMPLATE_DIR, f"{template_type}.svg")
    if os.path.exists(template_path):
        with open(template_path, "r", encoding="utf-8") as handle:
            content = handle.read()
        match = re.search(r'viewBox="0 0 ([0-9.]+) ([0-9.]+)"', content)
        if match:
            return float(match.group(1)), float(match.group(2))
    return DEFAULT_VIEWBOX.get(template_type, (960, 600))


def _scoped_id(scope: str, base_id: str) -> str:
    return f"{scope}-{base_id}" if scope else base_id


def render_defs(style_index: int, style: Dict[str, object], *, scope: str = "", profile_name: str = "standalone") -> str:
    marker_scale = str(style.get("_marker_scale", "standard"))
    if marker_scale == "journal":
        marker_size, marker_height, ref_x, ref_y, poly = ("6.5", "4.8", "5.8", "2.4", "0 0, 6.5 2.4, 0 4.8")
    elif marker_scale == "compact" or style_index == 4:
        marker_size, marker_height, ref_x, ref_y, poly = ("7.5", "5.6", "6.6", "2.8", "0 0, 7.5 2.8, 0 5.6")
    else:
        marker_size, marker_height, ref_x, ref_y, poly = ("8.5", "6.2", "7.6", "3.1", "0 0, 8.5 3.1, 0 6.2")
    color_map = style_value(style, "arrow_colors")
    marker_lines = []
    for key, color in color_map.items():
        marker_id = _scoped_id(scope, MARKER_IDS.get(key, "arrowA"))
        marker_lines.append(
            f'    <marker id="{marker_id}" markerWidth="{marker_size}" markerHeight="{marker_height}" '
            f'refX="{ref_x}" refY="{ref_y}" orient="auto">'
        )
        marker_lines.append(f'      <polygon points="{poly}" fill="{color}"/>')
        marker_lines.append("    </marker>")

    er_stroke = str(color_map.get("neutral", "#64748b"))
    er_fill = str(style_value(style, "node_fill"))
    er_sw = "1.1" if marker_scale == "journal" else "1.6"
    er_w, er_h = ("10", "9") if marker_scale == "journal" else ("14", "12")
    for er_name, er_body in (
        ("erOne", f'<path d="M 7 2 L 7 12 M 10.5 2 L 10.5 12" fill="none" stroke="{er_stroke}" stroke-width="{er_sw}" stroke-linecap="round"/>'),
        ("erMany", f'<path d="M 4 7 L 14 2 M 4 7 L 14 7 M 4 7 L 14 12 M 3.5 2.5 L 3.5 11.5" fill="none" stroke="{er_stroke}" stroke-width="{er_sw}" stroke-linecap="round"/>'),
        ("erZeroOne", f'<circle cx="4.5" cy="7" r="2.8" fill="{er_fill}" stroke="{er_stroke}" stroke-width="{er_sw}"/><path d="M 10.5 2 L 10.5 12" fill="none" stroke="{er_stroke}" stroke-width="{er_sw}" stroke-linecap="round"/>'),
        ("erZeroMany", f'<circle cx="3.5" cy="7" r="2.5" fill="{er_fill}" stroke="{er_stroke}" stroke-width="{er_sw}"/><path d="M 6.5 7 L 14 2 M 6.5 7 L 14 7 M 6.5 7 L 14 12" fill="none" stroke="{er_stroke}" stroke-width="{er_sw}" stroke-linecap="round"/>'),
    ):
        er_id = _scoped_id(scope, er_name)
        marker_lines.append(
            f'    <marker id="{er_id}" viewBox="0 0 16 14" markerWidth="{er_w}" markerHeight="{er_h}" refX="14" refY="7" orient="auto-start-reverse">'
        )
        marker_lines.append(f"      {er_body}")
        marker_lines.append("    </marker>")

    filters = []
    if style_value(style, "shadow") and profile_name == "standalone":
        soft_id = _scoped_id(scope, "shadowSoft")
        glass_id = _scoped_id(scope, "shadowGlass")
        filters.extend(
            [
                f'    <filter id="{soft_id}" x="-20%" y="-20%" width="140%" height="160%">',
                '      <feDropShadow dx="0" dy="3" stdDeviation="6" flood-color="#0f172a" flood-opacity="0.12"/>',
                "    </filter>",
                f'    <filter id="{glass_id}" x="-20%" y="-20%" width="140%" height="160%">',
                '      <feDropShadow dx="0" dy="10" stdDeviation="16" flood-color="#020617" flood-opacity="0.28"/>',
                "    </filter>",
            ]
        )

    if style_index == 3 and profile_name == "standalone":
        grid_id = _scoped_id(scope, "blueprintGrid")
        filters.extend(
            [
                f'    <pattern id="{grid_id}" width="32" height="32" patternUnits="userSpaceOnUse">',
                '      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#0ea5e9" stroke-opacity="0.14" stroke-width="0.8"/>',
                "    </pattern>",
            ]
        )
    if style_index == 2 and profile_name == "standalone":
        filters.extend(
            [
                f'    <linearGradient id="{_scoped_id(scope, "terminalGradient")}" x1="0%" y1="0%" x2="100%" y2="100%">',
                '      <stop offset="0%" stop-color="#0f0f1a"/>',
                '      <stop offset="100%" stop-color="#1a1a2e"/>',
                "    </linearGradient>",
                f'    <filter id="{_scoped_id(scope, "glowBlue")}" x="-30%" y="-30%" width="160%" height="160%">',
                '      <feDropShadow dx="0" dy="0" stdDeviation="5" flood-color="#3b82f6" flood-opacity="0.65"/>',
                "    </filter>",
                f'    <filter id="{_scoped_id(scope, "glowPurple")}" x="-30%" y="-30%" width="160%" height="160%">',
                '      <feDropShadow dx="0" dy="0" stdDeviation="5" flood-color="#a855f7" flood-opacity="0.72"/>',
                "    </filter>",
                f'    <filter id="{_scoped_id(scope, "glowGreen")}" x="-30%" y="-30%" width="160%" height="160%">',
                '      <feDropShadow dx="0" dy="0" stdDeviation="5" flood-color="#22c55e" flood-opacity="0.62"/>',
                "    </filter>",
                f'    <filter id="{_scoped_id(scope, "glowOrange")}" x="-30%" y="-30%" width="160%" height="160%">',
                '      <feDropShadow dx="0" dy="0" stdDeviation="5" flood-color="#f97316" flood-opacity="0.62"/>',
                "    </filter>",
            ]
        )

    sel_prefix = f"#{scope} " if scope else ""
    title_weight = 600 if profile_name == "web-slide" else 700
    node_title_size = style.get("_node_title_size", 18)
    node_title_weight = style.get("_node_title_weight", 700)
    node_sub_size = style.get("_node_sub_size", 12)
    section_size = style.get("_section_size", 13)
    arrow_label_size = style.get("_arrow_label_size", 12)
    legend_size = style.get("_legend_size", 12)
    footnote_size = style.get("_footnote_size", 12)
    section_weight = 600 if profile_name == "web-slide" else 700
    type_weight = 600 if profile_name in {"web-slide", "journal-single", "journal-double"} else 700

    styles = [
        f"    {sel_prefix}text {{ font-family: {style_value(style, 'font_family')}; }}",
        f"    {sel_prefix}.title {{ font-size: {style_value(style, 'title_size')}px; font-weight: {title_weight}; fill: {style_value(style, 'title_fill')}; }}",
        f"    {sel_prefix}.subtitle {{ font-size: {style_value(style, 'subtitle_size')}px; font-weight: 500; fill: {style_value(style, 'subtitle_fill')}; }}",
        f"    {sel_prefix}.panel-label {{ font-size: 10.7px; font-weight: 700; fill: {style_value(style, 'title_fill')}; }}",
        f"    {sel_prefix}.section {{ font-size: {section_size}px; font-weight: {section_weight}; fill: {style_value(style, 'section_label_fill')}; letter-spacing: 0.08em; }}",
        f"    {sel_prefix}.section-sub {{ font-size: {node_sub_size}px; font-weight: 500; fill: {style_value(style, 'section_sub_fill')}; }}",
        f"    {sel_prefix}.node-title {{ font-size: {node_title_size}px; font-weight: {node_title_weight}; fill: {style_value(style, 'text_primary')}; }}",
        f"    {sel_prefix}.node-sub {{ font-size: {node_sub_size}px; font-weight: 500; fill: {style_value(style, 'text_secondary')}; }}",
        f"    {sel_prefix}.node-type {{ font-size: {style_value(style, 'type_label_size')}px; font-weight: {type_weight}; fill: {style_value(style, 'type_label_fill')}; letter-spacing: 0.06em; }}",
        f"    {sel_prefix}.arrow-label {{ font-size: {arrow_label_size}px; font-weight: 500; fill: {style_value(style, 'arrow_label_fill')}; }}",
        f"    {sel_prefix}.legend {{ font-size: {legend_size}px; font-weight: 500; fill: {style_value(style, 'legend_fill')}; }}",
        f"    {sel_prefix}.footnote {{ font-size: {footnote_size}px; font-weight: 500; fill: {style_value(style, 'text_muted')}; }}",
    ]
    return "\n".join(
        ["  <defs>"] + marker_lines + filters + ["    <style>"] + styles + ["    </style>", "  </defs>"]
    )


def render_canvas(style_index: int, style: Dict[str, object], width: float, height: float, *, scope: str = "", profile_name: str = "standalone") -> str:
    background = str(style_value(style, "background"))
    if background.lower() in {"none", "transparent"} or profile_name == "web-slide":
        return ""
    if style_index == 2 and profile_name == "standalone":
        return f'  <rect width="{width}" height="{height}" fill="url(#{_scoped_id(scope, "terminalGradient")})"/>'
    parts = [f'  <rect width="{width}" height="{height}" fill="{background}"/>']
    if style_index == 3 and profile_name == "standalone":
        parts.append(f'  <rect width="{width}" height="{height}" fill="url(#{_scoped_id(scope, "blueprintGrid")})"/>')
    return "\n".join(parts)


def title_position(style: Dict[str, object], width: float, *, is_journal: bool = False) -> Tuple[float, str]:
    if style_value(style, "title_align") == "left":
        return (14.0 if is_journal else 48.0), "start"
    return width / 2.0, "middle"


def _should_show_header(data: Dict[str, object], profile_name: str) -> bool:
    explicit = data.get("show_header")
    if isinstance(explicit, bool):
        return explicit
    if profile_name == "web-slide":
        return False
    if profile_name.startswith("journal"):
        return bool(str(data.get("title", "")).strip())
    return True


def render_title_block(style: Dict[str, object], data: Dict[str, object], width: float, *, profile_name: str = "standalone") -> Tuple[str, float]:
    is_journal = profile_name.startswith("journal")
    panel_label = str(data.get("panel_label", "")).strip()
    parts: List[str] = []
    if panel_label:
        px = 8.0 if is_journal else 20.0
        py = 13.0 if is_journal else 28.0
        parts.append(f'  <text x="{px}" y="{py}" text-anchor="start" class="panel-label">{normalize_text(panel_label)}</text>')

    if not _should_show_header(data, profile_name):
        top_clearance = (18.0 if panel_label else 10.0) if is_journal else (36.0 if panel_label else 20.0)
        return "\n".join(parts), top_clearance

    title = str(data.get("title", "Diagram"))
    subtitle = str(data.get("subtitle", ""))
    x, anchor = title_position(style, width, is_journal=is_journal)
    if is_journal:
        if panel_label and anchor == "start":
            x = max(x, 22.0)
        avail_hdr_w = max(80.0, width - x - 12.0 if anchor == "start" else width - 24.0)
        title_fs = to_float(style_value(style, "title_size"))
        sub_fs = to_float(style_value(style, "subtitle_size"))
        title_lines = _wrap_for_box(title, avail_hdr_w, title_fs, max_lines=2)
        cursor_y = 14.0
        for idx_t, tline in enumerate(title_lines):
            parts.append(f'  <text x="{x}" y="{round(cursor_y, 2)}" text-anchor="{anchor}" class="title">{_format_rich_inline(tline)}</text>')
            cursor_y += title_fs * 1.15 if idx_t < len(title_lines) - 1 else 11.0
        if subtitle:
            sub_lines = _wrap_for_box(subtitle, avail_hdr_w, sub_fs, max_lines=3)
            for sline in sub_lines:
                parts.append(f'  <text x="{x}" y="{round(cursor_y, 2)}" text-anchor="{anchor}" class="subtitle">{_format_rich_inline(sline)}</text>')
                cursor_y += sub_fs * 1.18
        return "\n".join(parts), cursor_y + 4.0

    if anchor == "middle":
        parts.append(f'  <text x="{x}" y="52" text-anchor="{anchor}" class="title">{_format_rich_inline(title)}</text>')
        cursor_y = 78.0
        if subtitle:
            parts.append(f'  <text x="{x}" y="{cursor_y}" text-anchor="{anchor}" class="subtitle">{_format_rich_inline(subtitle)}</text>')
            cursor_y += 22.0
        return "\n".join(parts), cursor_y + 10.0

    parts.append(f'  <text x="{x}" y="46" text-anchor="{anchor}" class="title">{_format_rich_inline(title)}</text>')
    cursor_y = 70.0
    if subtitle:
        parts.append(f'  <text x="{x}" y="{cursor_y}" text-anchor="{anchor}" class="subtitle">{_format_rich_inline(subtitle)}</text>')
        cursor_y += 18.0
    if style_value(style, "title_divider"):
        parts.append(
            f'  <line x1="48" y1="{cursor_y + 10}" x2="{width - 48}" y2="{cursor_y + 10}" '
            f'stroke="{style_value(style, "section_stroke")}" stroke-width="1"/>'
        )
        cursor_y += 24.0
    return "\n".join(parts), cursor_y + 8.0


def render_window_controls(data: Dict[str, object], style_index: int, width: float) -> str:
    controls = data.get("window_controls")
    if not controls:
        return ""
    if controls is True:
        controls = ["#ef4444", "#f59e0b", "#10b981"]
    if style_index != 2:
        return ""
    cursor_x = 20.0
    lines = []
    for color in controls:
        lines.append(f'  <circle cx="{cursor_x}" cy="20" r="5.5" fill="{color}"/>')
        cursor_x += 18
    return "\n".join(lines)


def render_header_meta(data: Dict[str, object], style: Dict[str, object], width: float) -> str:
    meta_left = normalize_text(data.get("meta_left", ""))
    meta_center = normalize_text(data.get("meta_center", ""))
    meta_right = normalize_text(data.get("meta_right", ""))
    if not any([meta_left, meta_center, meta_right]):
        return ""
    fill = str(data.get("meta_fill", style_value(style, "text_muted")))
    size = to_float(data.get("meta_size", 11))
    lines = []
    if meta_left:
        lines.append(f'  <text x="28" y="24" font-size="{size}" font-weight="600" fill="{fill}">{meta_left}</text>')
    if meta_center:
        lines.append(f'  <text x="{width / 2}" y="24" text-anchor="middle" font-size="{size}" font-weight="600" fill="{fill}">{meta_center}</text>')
    if meta_right:
        lines.append(f'  <text x="{width - 28}" y="24" text-anchor="end" font-size="{size}" font-weight="600" fill="{fill}">{meta_right}</text>')
    return "\n".join(lines)


def render_blueprint_title_block(
    data: Dict[str, object],
    style: Dict[str, object],
    style_index: int,
    width: float,
    height: float,
) -> Tuple[str, Optional[Bounds]]:
    if style_index != 3:
        return "", None
    block = data.get("blueprint_title_block")
    if not block:
        return "", None
    raw_left = str(block.get("left_caption", "REV: 1.0"))
    raw_center = str(block.get("center_caption", "AUTO-GENERATED"))
    raw_right = str(block.get("right_caption", "DWG: ARCH-001"))
    min_cap_w = _measure_text_px(raw_left, 9.5) + _measure_text_px(raw_center, 9.5) + _measure_text_px(raw_right, 9.5) + 52.0
    min_ttl_w = _measure_text_px(block.get("title", data.get("title", "")), 18.0) + 32.0
    block_width = max(to_float(block.get("width", 256)), min_cap_w, min_ttl_w)
    block_height = max(76.0, to_float(block.get("height", 92)))
    supplied_x = to_float(block.get("x", width - block_width - 28))
    x = min(supplied_x, max(28.0, width - block_width - 28))
    y = to_float(block.get("y", height - block_height - 18))
    title = normalize_text(block.get("title", data.get("title", "")))
    subtitle = normalize_text(block.get("subtitle", "SYSTEM ARCHITECTURE"))
    left_caption = normalize_text(raw_left)
    center_caption = normalize_text(raw_center)
    right_caption = normalize_text(raw_right)
    stroke = str(block.get("stroke", style_value(style, "section_stroke")))
    fill = str(block.get("fill", "#0b3552"))
    title_fill = str(block.get("title_fill", style_value(style, "text_primary")))
    sub_fill = str(block.get("subtitle_fill", style_value(style, "section_label_fill")))
    muted_fill = str(block.get("muted_fill", style_value(style, "text_muted")))
    div2_y = y + block_height - 22
    cap_y = y + block_height - 7
    title_y = y + 18 + (div2_y - (y + 18)) / 2 + 6
    left_w = _measure_text_px(raw_left, 9.5)
    right_w = _measure_text_px(raw_right, 9.5)
    center_x = x + (12 + left_w + (block_width - 12 - right_w)) / 2
    lines = [
        f'  <rect x="{round(x, 2)}" y="{round(y, 2)}" width="{round(block_width, 2)}" height="{round(block_height, 2)}" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>',
        f'  <line x1="{round(x, 2)}" y1="{round(y + 18, 2)}" x2="{round(x + block_width, 2)}" y2="{round(y + 18, 2)}" stroke="{stroke}" stroke-width="1"/>',
        f'  <line x1="{round(x, 2)}" y1="{round(div2_y, 2)}" x2="{round(x + block_width, 2)}" y2="{round(div2_y, 2)}" stroke="{stroke}" stroke-width="1"/>',
        f'  <text x="{round(x + block_width / 2, 2)}" y="{round(y + 13, 2)}" text-anchor="middle" font-size="10" font-weight="600" fill="{muted_fill}">{subtitle}</text>',
        f'  <text x="{round(x + block_width / 2, 2)}" y="{round(title_y, 2)}" text-anchor="middle" font-size="17" font-weight="700" fill="{title_fill}">{title}</text>',
        f'  <text x="{round(x + 12, 2)}" y="{round(cap_y, 2)}" font-size="9.5" font-weight="600" fill="{muted_fill}">{left_caption}</text>',
        f'  <text x="{round(center_x, 2)}" y="{round(cap_y, 2)}" text-anchor="middle" font-size="9.5" font-weight="600" fill="{sub_fill}">{center_caption}</text>',
        f'  <text x="{round(x + block_width - 12, 2)}" y="{round(cap_y, 2)}" text-anchor="end" font-size="9.5" font-weight="600" fill="{muted_fill}">{right_caption}</text>',
    ]
    return "\n".join(lines), rectangle_bounds(x - 6, y - 6, block_width + 12, block_height + 12)


def infer_shape(kind: str) -> str:
    mapping = {
        "rect": "rect",
        "double_rect": "rect",
        "cylinder": "rect",
        "document": "rect",
        "folder": "rect",
        "terminal": "rect",
        "hexagon": "rect",
        "circle_cluster": "cluster",
        "user_avatar": "rect",
        "bot": "rect",
        "speech": "rect",
        "icon_box": "rect",
        "diamond": "diamond",
        "milestone": "diamond",
        "circle": "circle",
        "ellipse": "ellipse",
        "use-case": "ellipse",
        "actor": "actor",
        "entity": "entity",
        "state": "state",
        "initial": "circle",
        "final": "circle",
        "terminator": "ellipse",
        "participant": "rect",
        "timeline-event": "rect",
        "process": "rect",
        "external-entity": "rect",
        "data-store": "rect",
        "trapezoid": "rect",
        "polygon": "rect",
        "bar": "rect",
        "label": "rect",
    }
    return mapping.get(kind, "rect")


def node_bounds(data: Dict[str, object]) -> Bounds:
    kind = str(data.get("kind", data.get("shape", "rect")))
    x = to_float(data.get("x"))
    y = to_float(data.get("y"))
    if kind in {"circle", "initial", "final"} and "r" in data:
        r = to_float(data.get("r"))
        return (x, y, x + 2 * r, y + 2 * r)
    width = to_float(data.get("width", 180))
    height = to_float(data.get("height", 76))
    return (x, y, x + width, y + height)


def union_bounds(bounds: Sequence[Bounds]) -> Optional[Bounds]:
    if not bounds:
        return None
    return (
        min(item[0] for item in bounds),
        min(item[1] for item in bounds),
        max(item[2] for item in bounds),
        max(item[3] for item in bounds),
    )


def _text_width(text: object, char_width: float = 9.5, minimum: float = 0.0) -> float:
    return max(minimum, _measure_text_px(text, char_width * 1.65))


def visual_node_bounds(data: Dict[str, object], *, is_journal: bool = False) -> Bounds:
    left, top, right, bottom = node_bounds(data)
    kind = str(data.get("kind", data.get("shape", "rect")))
    cx = (left + right) / 2
    title_fs = 9.3 if is_journal else 18.0
    sub_fs = 8.0 if is_journal else 12.0
    if kind in {"document", "folder", "bot", "actor", "initial", "final"}:
        label_width = max(
            _measure_text_px(data.get("label"), title_fs),
            _measure_text_px(data.get("sublabel"), sub_fs),
        )
        if label_width:
            left = min(left, cx - label_width / 2 - 4)
            right = max(right, cx + label_width / 2 + 4)
    if kind in {"document", "folder", "bot"}:
        ext = (30 if data.get("tags") else 22) if is_journal else (64 if data.get("tags") else 46)
        bottom += ext
    elif kind == "terminal" and data.get("sublabel"):
        bottom += 14 if is_journal else 26
    elif kind in {"actor", "initial", "final"} and data.get("label"):
        bottom += (14 if is_journal else 24) + ((10 if is_journal else 18) if data.get("sublabel") else 0)
    elif kind == "speech":
        bottom += 10 if is_journal else 18
    elif kind == "label" and data.get("label"):
        lbl_fs = 8.0 if is_journal else 14.0
        lbl_w = _measure_text_px(data.get("label"), lbl_fs)
        anchor = str(data.get("text_anchor", "middle")).lower()
        if anchor == "start":
            right = max(right, left + lbl_w + 4)
        elif anchor == "end":
            left = min(left, right - lbl_w - 4)
        else:
            left = min(left, cx - lbl_w / 2 - 4)
            right = max(right, cx + lbl_w / 2 + 4)
    if data.get("tags"):
        tags = data.get("tags", [])
        tag_fs = 7.5 if is_journal else 11.0
        tags_width = sum(max(36 if is_journal else 58, _measure_text_px(tag.get("label", ""), tag_fs) + (10 if is_journal else 16)) + 6 for tag in tags)
        left = min(left, node_bounds(data)[0] + 8)
        right = max(right, node_bounds(data)[0] + 12 + tags_width)
    return (left, top, right, bottom)


def explicit_content_bounds(data: Dict[str, object], *, is_journal: bool = False) -> Optional[Bounds]:
    bounds: List[Bounds] = []
    node_lookup: Dict[str, Bounds] = {}
    for node in data.get("nodes", []):
        item = visual_node_bounds(node, is_journal=is_journal)
        bounds.append(item)
        node_lookup[str(node.get("id"))] = node_bounds(node)
    for container in data.get("containers", []):
        x = to_float(container["x"])
        y = to_float(container["y"])
        width = to_float(container["width"])
        height = to_float(container["height"])
        bounds.append(rectangle_bounds(x, y, width, height))
        side_label = str(container.get("side_label", "")).strip()
        if side_label:
            side_x = to_float(container.get("side_label_x", max(14 if is_journal else 28, x - 18)))
            side_y = to_float(container.get("side_label_y", y + height / 2))
            side_fs = to_float(container.get("side_label_size", 8.0 if is_journal else 14.0))
            text_width = _measure_text_px(side_label, side_fs)
            anchor = str(container.get("side_label_anchor", "end"))
            if anchor == "start":
                bounds.append((side_x, side_y - side_fs, side_x + text_width, side_y + 6))
            elif anchor == "middle":
                bounds.append((side_x - text_width / 2, side_y - side_fs, side_x + text_width / 2, side_y + 6))
            else:
                bounds.append((side_x - text_width, side_y - side_fs, side_x, side_y + 6))
    for arrow in data.get("arrows", []):
        points: List[Point] = []
        source = arrow.get("source")
        target = arrow.get("target")
        if source in node_lookup:
            s = node_lookup[str(source)]
            points.append(((s[0] + s[2]) / 2, (s[1] + s[3]) / 2))
        else:
            points.append((to_float(arrow.get("x1")), to_float(arrow.get("y1"))))
        for point in arrow.get("route_points", []):
            points.append((to_float(point[0]), to_float(point[1])))
        if target in node_lookup:
            t = node_lookup[str(target)]
            points.append(((t[0] + t[2]) / 2, (t[1] + t[3]) / 2))
        else:
            points.append((to_float(arrow.get("x2")), to_float(arrow.get("y2"))))
        if points:
            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            bounds.append((min(xs) - 8, min(ys) - 8, max(xs) + 12, max(ys) + 12))
    return union_bounds(bounds)


def translate_content(data: Dict[str, object], dx: float, dy: float) -> None:
    if not dx and not dy:
        return
    for node in data.get("nodes", []):
        node["x"] = to_float(node.get("x")) + dx
        if "y" in node:
            node["y"] = to_float(node.get("y")) + dy
    for container in data.get("containers", []):
        container["x"] = to_float(container.get("x")) + dx
        container["y"] = to_float(container.get("y")) + dy
        if "side_label_x" in container:
            container["side_label_x"] = to_float(container["side_label_x"]) + dx
        if "side_label_y" in container:
            container["side_label_y"] = to_float(container["side_label_y"]) + dy
    for arrow in data.get("arrows", []):
        for field, delta in (("x1", dx), ("x2", dx), ("y1", dy), ("y2", dy)):
            if field in arrow:
                arrow[field] = to_float(arrow[field]) + delta
        if "route_points" in arrow:
            arrow["route_points"] = [
                [to_float(point[0]) + dx, to_float(point[1]) + dy]
                for point in arrow["route_points"]
            ]
        if "corridor_x" in arrow:
            arrow["corridor_x"] = [to_float(value) + dx for value in arrow["corridor_x"]]
        if "corridor_y" in arrow:
            arrow["corridor_y"] = [to_float(value) + dy for value in arrow["corridor_y"]]
    for field, delta in (("legend_x", dx), ("footer_x", dx), ("legend_y", dy), ("footer_y", dy)):
        if field in data:
            data[field] = to_float(data[field]) + delta
    block = data.get("blueprint_title_block")
    if isinstance(block, dict):
        if "x" in block:
            block["x"] = to_float(block["x"]) + dx
        if "y" in block:
            block["y"] = to_float(block["y"]) + dy


def normalize_node(node_data: Dict[str, object], fallback_id: str) -> Node:
    kind = str(node_data.get("kind", node_data.get("shape", "rect")))
    bounds = node_bounds(node_data)
    left, top, right, bottom = bounds
    return Node(
        node_id=str(node_data.get("id", fallback_id)),
        kind=kind,
        shape=infer_shape(kind),
        data=node_data,
        bounds=bounds,
        cx=(left + right) / 2,
        cy=(top + bottom) / 2,
    )


def _infer_cardinal_port(node: Node, toward: Point) -> str:
    left, top, right, bottom = node.bounds
    dx = toward[0] - node.cx
    dy = toward[1] - node.cy
    width = max(1.0, right - left)
    height = max(1.0, bottom - top)
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return "right"
    if abs(dx) * height >= abs(dy) * width:
        return "right" if dx >= 0 else "left"
    return "bottom" if dy >= 0 else "top"


def anchor_on_side(node: Node, side: str, offset: float = 0.0, *, is_journal: bool = False) -> Point:
    left, top, right, bottom = node.bounds
    cx, cy = node.cx, node.cy
    width = max(1.0, right - left)
    height = max(1.0, bottom - top)
    side = side.lower()
    if side in {"left", "right"}:
        y = min(max(cy + offset, top + 4.0), bottom - 4.0)
        if node.shape == "diamond":
            ratio = min(0.92, abs(y - cy) / max(height / 2, 1e-6))
            x_span = (width / 2) * (1.0 - ratio)
            return (cx - x_span if side == "left" else cx + x_span, y)
        if node.shape in {"circle", "ellipse"}:
            ratio = min(0.92, (y - cy) / max(height / 2, 1e-6))
            x_span = (width / 2) * math.sqrt(max(0.0, 1.0 - ratio * ratio))
            return (cx - x_span if side == "left" else cx + x_span, y)
        if node.kind == "hexagon":
            inset = min(22.0, width * 0.22)
            ratio = min(1.0, abs(y - cy) / max(height / 2, 1e-6))
            return (left + inset * ratio if side == "left" else right - inset * ratio, y)
        return (left if side == "left" else right, y)
    if side in {"top", "bottom"}:
        x = min(max(cx + offset, left + 4.0), right - 4.0)
        if node.shape == "diamond":
            ratio = min(0.92, abs(x - cx) / max(width / 2, 1e-6))
            y_span = (height / 2) * (1.0 - ratio)
            return (x, cy - y_span if side == "top" else cy + y_span)
        if node.shape in {"circle", "ellipse"}:
            ratio = min(0.92, (x - cx) / max(width / 2, 1e-6))
            y_span = (height / 2) * math.sqrt(max(0.0, 1.0 - ratio * ratio))
            return (x, cy - y_span if side == "top" else cy + y_span)
        if side == "bottom" and node.kind in {"document", "folder", "bot"}:
            ext_bottom = visual_node_bounds(node.data, is_journal=is_journal)[3] - (2.0 if is_journal else 4.0)
            return (x, max(bottom, ext_bottom))
        return (x, top if side == "top" else bottom)
    if side == "top-left":
        return (left, top)
    if side == "top-right":
        return (right, top)
    if side == "bottom-left":
        return (left, bottom)
    if side == "bottom-right":
        return (right, bottom)
    return (cx, cy)


def anchor_point(node: Node, toward: Point, port: Optional[str] = None, offset: float = 0.0, *, is_journal: bool = False) -> Point:
    resolved = port.lower() if port else _infer_cardinal_port(node, toward)
    return anchor_on_side(node, resolved, offset, is_journal=is_journal)


def compute_port_slots(
    arrows_data: Sequence[Dict[str, object]],
    node_map: Dict[str, Node],
    *,
    is_journal: bool = False,
) -> List[Tuple[Point, Optional[str], Point, Optional[str]]]:
    """Distribute shared cardinal ports evenly so fan-in/fan-out arrows do not stack."""
    resolved_ports: List[Tuple[Optional[Node], Optional[str], Optional[Node], Optional[str]]] = []
    buckets: Dict[Tuple[str, str], List[Tuple[float, int, str]]] = {}

    for idx, arrow in enumerate(arrows_data):
        src_node = node_map.get(str(arrow.get("source"))) if arrow.get("source") else None
        tgt_node = node_map.get(str(arrow.get("target"))) if arrow.get("target") else None
        start_hint = (to_float(arrow.get("x1")), to_float(arrow.get("y1")))
        end_hint = (to_float(arrow.get("x2")), to_float(arrow.get("y2")))

        src_port: Optional[str] = None
        if src_node is not None:
            raw_sp = str(arrow.get("source_port", "")).strip().lower()
            toward = end_hint if tgt_node is None else (tgt_node.cx, tgt_node.cy)
            src_port = raw_sp if raw_sp else _infer_cardinal_port(src_node, toward)
            if src_port in {"top", "bottom", "left", "right"}:
                transverse = toward[0] if src_port in {"top", "bottom"} else toward[1]
                buckets.setdefault((src_node.node_id, src_port), []).append((transverse, idx, "src"))

        tgt_port: Optional[str] = None
        if tgt_node is not None:
            raw_tp = str(arrow.get("target_port", "")).strip().lower()
            toward = start_hint if src_node is None else (src_node.cx, src_node.cy)
            tgt_port = raw_tp if raw_tp else _infer_cardinal_port(tgt_node, toward)
            if tgt_port in {"top", "bottom", "left", "right"}:
                transverse = toward[0] if tgt_port in {"top", "bottom"} else toward[1]
                buckets.setdefault((tgt_node.node_id, tgt_port), []).append((transverse, idx, "tgt"))

        resolved_ports.append((src_node, src_port, tgt_node, tgt_port))

    offsets: Dict[Tuple[int, str], float] = {}
    step_pref = 10.0 if is_journal else 22.0
    for (node_id, side), entries in buckets.items():
        if len(entries) <= 1:
            continue
        node = node_map[node_id]
        if node.kind in {"initial", "final", "milestone"}:
            continue
        left, top, right, bottom = node.bounds
        edge_len = (right - left) if side in {"top", "bottom"} else (bottom - top)
        max_span = max(8.0, edge_len * (0.42 if node.shape in {"diamond", "ellipse"} else 0.62))
        usable_span = min(max_span, (len(entries) - 1) * step_pref)
        ordered = sorted(entries, key=lambda item: (item[0], item[1]))
        for rank, (_, arrow_idx, role) in enumerate(ordered):
            frac = -0.5 + rank / (len(ordered) - 1)
            offsets[(arrow_idx, role)] = round(frac * usable_span, 2)

    anchors: List[Tuple[Point, Optional[str], Point, Optional[str]]] = []
    for idx, arrow in enumerate(arrows_data):
        src_node, src_port, tgt_node, tgt_port = resolved_ports[idx]
        if src_node is not None and src_port is not None:
            start_pt = anchor_on_side(src_node, src_port, offsets.get((idx, "src"), 0.0), is_journal=is_journal)
        else:
            start_pt = (to_float(arrow.get("x1")), to_float(arrow.get("y1")))
        if tgt_node is not None and tgt_port is not None:
            end_pt = anchor_on_side(tgt_node, tgt_port, offsets.get((idx, "tgt"), 0.0), is_journal=is_journal)
        else:
            end_pt = (to_float(arrow.get("x2")), to_float(arrow.get("y2")))
        anchors.append((start_pt, src_port, end_pt, tgt_port))
    return anchors


def expand_bounds(bounds: Bounds, padding: float) -> Bounds:
    left, top, right, bottom = bounds
    return (left - padding, top - padding, right + padding, bottom + padding)


def inset_bounds(bounds: Bounds, margin: float = 2.0) -> Optional[Bounds]:
    left, top, right, bottom = bounds
    if right - left <= margin * 2 + 1.0 or bottom - top <= margin * 2 + 1.0:
        return None
    return (left + margin, top + margin, right - margin, bottom - margin)


def segment_hits_bounds(p1: Point, p2: Point, bounds: Bounds) -> bool:
    x1, y1 = p1
    x2, y2 = p2
    left, top, right, bottom = bounds
    eps = 1e-6
    left += eps
    top += eps
    right -= eps
    bottom -= eps
    if left >= right or top >= bottom:
        return False
    dx = x2 - x1
    dy = y2 - y1
    t_min, t_max = 0.0, 1.0
    for p, q in ((-dx, x1 - left), (dx, right - x1), (-dy, y1 - top), (dy, bottom - y1)):
        if abs(p) < eps:
            if q < 0:
                return False
            continue
        ratio = q / p
        if p < 0:
            t_min = max(t_min, ratio)
        else:
            t_max = min(t_max, ratio)
        if t_min > t_max:
            return False
    return t_max - t_min > eps


def segment_axis(p1: Point, p2: Point) -> str:
    if abs(p1[1] - p2[1]) < 1e-6:
        return "horizontal"
    if abs(p1[0] - p2[0]) < 1e-6:
        return "vertical"
    return "other"


_PORT_OUTWARD_VEC: Dict[str, Tuple[float, float]] = {
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
    "top": (0.0, -1.0),
    "bottom": (0.0, 1.0),
}


def port_axis(port: Optional[str]) -> Optional[str]:
    if not port:
        return None
    port = port.lower()
    if port in {"left", "right"}:
        return "horizontal"
    if port in {"top", "bottom"}:
        return "vertical"
    return None


def _valid_port_tangents(
    points: Sequence[Point],
    source_port: Optional[str],
    target_port: Optional[str],
    *,
    min_stub: float = 5.0,
) -> bool:
    if len(points) < 2:
        return False
    if source_port and source_port.lower() in _PORT_OUTWARD_VEC:
        ox, oy = _PORT_OUTWARD_VEC[source_port.lower()]
        dx, dy = points[1][0] - points[0][0], points[1][1] - points[0][1]
        ln = math.hypot(dx, dy)
        if ln < min_stub - 1e-3 or (dx * ox + dy * oy) / max(ln, 1e-9) < 0.98:
            return False
    if target_port and target_port.lower() in _PORT_OUTWARD_VEC:
        # Entering target_port moves opposite to target_port's outward normal
        ix, iy = -_PORT_OUTWARD_VEC[target_port.lower()][0], -_PORT_OUTWARD_VEC[target_port.lower()][1]
        dx, dy = points[-1][0] - points[-2][0], points[-1][1] - points[-2][1]
        ln = math.hypot(dx, dy)
        if ln < min_stub - 1e-3 or (dx * ix + dy * iy) / max(ln, 1e-9) < 0.98:
            return False
    return True


def offset_point(point: Point, port: Optional[str], distance: float) -> Point:
    if not port:
        return point
    x, y = point
    vec = _PORT_OUTWARD_VEC.get(port.lower())
    if not vec:
        return point
    return (x + vec[0] * distance, y + vec[1] * distance)


def route_length(points: Sequence[Point]) -> float:
    return sum(abs(x1 - x2) + abs(y1 - y2) for (x1, y1), (x2, y2) in zip(points, points[1:]))


def route_uses_lane(points: Sequence[Point], value: float, axis: str, tolerance: float = 1.0) -> bool:
    if axis == "x":
        return any(abs(x - value) <= tolerance for x, _ in points)
    return any(abs(y - value) <= tolerance for _, y in points)


def collision_count(points: Sequence[Point], obstacles: Sequence[Bounds]) -> int:
    return sum(
        1
        for p1, p2 in zip(points, points[1:])
        for obs in obstacles
        if segment_hits_bounds(p1, p2, obs)
    )


def route_is_orthogonal(points: Sequence[Point]) -> bool:
    return all(segment_axis(p1, p2) != "other" for p1, p2 in zip(points, points[1:]))


def route_score(
    points: Sequence[Point],
    hint_x: Sequence[float],
    hint_y: Sequence[float],
    source_port: Optional[str],
    target_port: Optional[str],
) -> float:
    length = route_length(points)
    bends = max(0, len(points) - 2)
    score = length + bends * 22
    if not _valid_port_tangents(points, source_port, target_port, min_stub=3.0):
        score += 2400
    for lane in hint_x:
        score -= 28 if route_uses_lane(points, lane, "x") else 0
    for lane in hint_y:
        score -= 28 if route_uses_lane(points, lane, "y") else 0
    return score


def simplify_points(points: Sequence[Point]) -> List[Point]:
    simplified: List[Point] = []
    for x, y in points:
        pt = (round(x, 2), round(y, 2))
        if simplified and pt == simplified[-1]:
            continue
        simplified.append(pt)

    collapsed: List[Point] = []
    for point in simplified:
        if len(collapsed) < 2:
            collapsed.append(point)
            continue
        x0, y0 = collapsed[-2]
        x1, y1 = collapsed[-1]
        x2, y2 = point
        # Collapse collinear forward segments, but never fold a 180-degree spike
        if abs(x0 - x1) < 1e-6 and abs(x1 - x2) < 1e-6:
            if (y1 - y0) * (y2 - y1) >= -1e-6:
                collapsed[-1] = point
                continue
        if abs(y0 - y1) < 1e-6 and abs(y1 - y2) < 1e-6:
            if (x1 - x0) * (x2 - x1) >= -1e-6:
                collapsed[-1] = point
                continue
        collapsed.append(point)
    return collapsed


def orthogonalize_points(points: Sequence[Point], obstacles: Sequence[Bounds]) -> List[Point]:
    if not points:
        return []
    result: List[Point] = [points[0]]
    for end in points[1:]:
        start = result[-1]
        if segment_axis(start, end) != "other":
            result.append(end)
            continue
        elbow_xy = (end[0], start[1])
        elbow_yx = (start[0], end[1])
        options = ([start, elbow_xy, end], [start, elbow_yx, end])
        best = min(
            options,
            key=lambda option: (
                collision_count(option, obstacles),
                route_length(option),
            ),
        )
        result.extend(best[1:])
    return simplify_points(result)


def route_collides(points: Sequence[Point], obstacles: Sequence[Bounds]) -> bool:
    return collision_count(points, obstacles) > 0


def format_orthogonal_path(points: Sequence[Point], radius: float = 0.0) -> str:
    if not points:
        return ""
    if len(points) <= 2 or radius <= 0.5:
        return "M " + " L ".join(f"{round(x, 2)},{round(y, 2)}" for x, y in points)
    cmds = [f"M {round(points[0][0], 2)},{round(points[0][1], 2)}"]
    for idx in range(1, len(points) - 1):
        p0 = points[idx - 1]
        p1 = points[idx]
        p2 = points[idx + 1]
        d1 = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        d2 = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        r = min(radius, d1 * 0.42, d2 * 0.42)
        if r < 1.5:
            cmds.append(f"L {round(p1[0], 2)},{round(p1[1], 2)}")
            continue
        u1x, u1y = (p1[0] - p0[0]) / d1, (p1[1] - p0[1]) / d1
        u2x, u2y = (p2[0] - p1[0]) / d2, (p2[1] - p1[1]) / d2
        enter = (round(p1[0] - u1x * r, 2), round(p1[1] - u1y * r, 2))
        leave = (round(p1[0] + u2x * r, 2), round(p1[1] + u2y * r, 2))
        cmds.append(f"L {enter[0]},{enter[1]} Q {round(p1[0], 2)},{round(p1[1], 2)} {leave[0]},{leave[1]}")
    cmds.append(f"L {round(points[-1][0], 2)},{round(points[-1][1], 2)}")
    return " ".join(cmds)


def build_orthogonal_route(
    start: Point,
    end: Point,
    obstacles: Sequence[Bounds],
    endpoint_interiors: Sequence[Bounds],
    arrow_data: Dict[str, object],
    *,
    source_port: Optional[str] = None,
    target_port: Optional[str] = None,
    is_journal: bool = False,
) -> List[Point]:
    sx, sy = start
    ex, ey = end
    default_pad = 9.0 if is_journal else 20.0
    default_stub = 8.0 if is_journal else 16.0
    min_stub = 4.0 if is_journal else 8.0
    routing_padding = to_float(arrow_data.get("routing_padding", default_pad))
    port_clearance = max(min_stub, to_float(arrow_data.get("port_clearance", default_stub)))
    source_port = source_port or (str(arrow_data.get("source_port", "")).strip().lower() or None)
    target_port = target_port or (str(arrow_data.get("target_port", "")).strip().lower() or None)
    inner_start = offset_point(start, source_port, port_clearance)
    inner_end = offset_point(end, target_port, port_clearance)
    all_raw_obstacles = list(obstacles) + list(endpoint_interiors)

    raw_manual_pts: List[Point] = [
        (to_float(pt[0]), to_float(pt[1])) for pt in arrow_data.get("route_points", [])
    ]
    manual_candidates: List[List[Point]] = []
    if raw_manual_pts:
        # Try direct manual route first (for coordinate-only sequence self-loops)
        if not source_port and not target_port:
            direct_manual = orthogonalize_points([start, *raw_manual_pts, end], all_raw_obstacles)
            if not route_collides(direct_manual, all_raw_obstacles):
                return direct_manual
        # Filter waypoints that sit inside endpoint port-clearance halos or on wrong sides of endpoints
        ep_halos = [expand_bounds(eb, max(6.0, port_clearance * 0.9)) for eb in endpoint_interiors]
        filtered_mid: List[Point] = []
        for wx, wy in raw_manual_pts:
            if math.hypot(wx - sx, wy - sy) < port_clearance * 0.95 or math.hypot(wx - ex, wy - ey) < port_clearance * 0.95:
                continue
            if any(hb[0] <= wx <= hb[2] and hb[1] <= wy <= hb[3] for hb in ep_halos):
                continue
            filtered_mid.append((wx, wy))
        if filtered_mid:
            stubbed_manual = orthogonalize_points(
                [start, inner_start, *filtered_mid, inner_end, end],
                all_raw_obstacles,
            )
            manual_candidates.append(stubbed_manual)

    # Direct straight line when start and end are aligned and ports oppose cleanly
    direct = simplify_points([start, end])
    if (
        len(direct) == 2
        and route_is_orthogonal(direct)
        and not route_collides(direct, all_raw_obstacles)
        and _valid_port_tangents(direct, source_port, target_port, min_stub=min_stub)
    ):
        return direct

    ssx, ssy = inner_start
    eex, eey = inner_end
    expanded = [expand_bounds(bounds, routing_padding) for bounds in obstacles] + list(endpoint_interiors)
    hint_x = [to_float(value) for value in arrow_data.get("corridor_x", [])] + [pt[0] for pt in raw_manual_pts]
    hint_y = [to_float(value) for value in arrow_data.get("corridor_y", [])] + [pt[1] for pt in raw_manual_pts]
    lane_x = sorted({ssx, eex, round((ssx + eex) / 2, 2), *hint_x, *[b[0] for b in expanded], *[b[2] for b in expanded]})
    lane_y = sorted({ssy, eey, round((ssy + eey) / 2, 2), *hint_y, *[b[1] for b in expanded], *[b[3] for b in expanded]})
    rail_pad = 10.0 if is_journal else 24.0
    if expanded:
        left_rail = min(b[0] for b in expanded) - rail_pad
        right_rail = max(b[2] for b in expanded) + rail_pad
        top_rail = min(b[1] for b in expanded) - rail_pad
        bottom_rail = max(b[3] for b in expanded) + rail_pad
    else:
        left_rail = min(ssx, eex) - 2 * rail_pad
        right_rail = max(ssx, eex) + 2 * rail_pad
        top_rail = min(ssy, eey) - 2 * rail_pad
        bottom_rail = max(ssy, eey) + 2 * rail_pad

    candidates = [
        *manual_candidates,
        [start, inner_start, inner_end, end],
        [start, inner_start, (eex, ssy), inner_end, end],
        [start, inner_start, (ssx, eey), inner_end, end],
        [start, inner_start, ((ssx + eex) / 2, ssy), ((ssx + eex) / 2, eey), inner_end, end],
        [start, inner_start, (ssx, (ssy + eey) / 2), (eex, (ssy + eey) / 2), inner_end, end],
        [start, inner_start, (left_rail, ssy), (left_rail, eey), inner_end, end],
        [start, inner_start, (right_rail, ssy), (right_rail, eey), inner_end, end],
        [start, inner_start, (ssx, top_rail), (eex, top_rail), inner_end, end],
        [start, inner_start, (ssx, bottom_rail), (eex, bottom_rail), inner_end, end],
    ]
    for x in lane_x:
        candidates.append([start, inner_start, (x, ssy), (x, eey), inner_end, end])
        for y in lane_y[:18]:
            candidates.append([start, inner_start, (ssx, y), (x, y), (x, eey), inner_end, end])
            candidates.append([start, inner_start, (x, ssy), (x, y), (eex, y), inner_end, end])
    for y in lane_y:
        candidates.append([start, inner_start, (ssx, y), (eex, y), inner_end, end])

    def _has_reversal(pts: Sequence[Point]) -> bool:
        for idx in range(len(pts) - 2):
            dx1, dy1 = pts[idx + 1][0] - pts[idx][0], pts[idx + 1][1] - pts[idx][1]
            dx2, dy2 = pts[idx + 2][0] - pts[idx + 1][0], pts[idx + 2][1] - pts[idx + 1][1]
            if dx1 * dx2 + dy1 * dy2 < -1e-6:
                return True
        return False

    best_route: Optional[List[Point]] = None
    best_score = float("inf")
    best_fallback: Optional[List[Point]] = None
    best_fb_key = (float("inf"), float("inf"), float("inf"))

    for cand_idx, candidate in enumerate(candidates):
        simplified = simplify_points(candidate)
        if not route_is_orthogonal(simplified) or _has_reversal(simplified):
            continue
        tangents_ok = _valid_port_tangents(simplified, source_port, target_port, min_stub=min_stub)
        raw_coll = collision_count(simplified, all_raw_obstacles)
        exp_coll = collision_count(simplified, expanded)
        score = route_score(simplified, hint_x, hint_y, source_port, target_port)
        if cand_idx < len(manual_candidates):
            score -= 55.0
        if exp_coll == 0 and raw_coll == 0 and tangents_ok:
            if score < best_score:
                best_score = score
                best_route = simplified
        else:
            fb_key = (0 if tangents_ok else 1, raw_coll, exp_coll * 100 + score)
            if fb_key < best_fb_key:
                best_fb_key = fb_key
                best_fallback = simplified

    if best_route is not None:
        return best_route
    if best_fallback is not None:
        return best_fallback
    return simplify_points([start, inner_start, (eex, ssy), inner_end, end])


def choose_label_position(points: Sequence[Point]) -> Point:
    segments = list(zip(points, points[1:]))
    if not segments:
        return points[0]
    best = max(segments, key=lambda seg: abs(seg[0][0] - seg[1][0]) + abs(seg[0][1] - seg[1][1]))
    return ((best[0][0] + best[1][0]) / 2, (best[0][1] + best[1][1]) / 2)


def color_for_flow(style: Dict[str, object], arrow_data: Dict[str, object]) -> str:
    if arrow_data.get("color"):
        return str(arrow_data["color"])
    flow = FLOW_ALIASES.get(str(arrow_data.get("flow", "control")).lower(), "control")
    return str(style_value(style, "arrow_colors")[flow])


def marker_for_color(style: Dict[str, object], color: str, arrow_data: Dict[str, object], *, scope: str = "") -> str:
    if arrow_data.get("marker"):
        return f"url(#{_scoped_id(scope, str(arrow_data['marker']))})"
    flow_raw = arrow_data.get("flow")
    if flow_raw and not arrow_data.get("color"):
        flow = FLOW_ALIASES.get(str(flow_raw).lower(), "control")
        return f"url(#{_scoped_id(scope, MARKER_IDS.get(flow, 'arrowA'))})"
    colors = style_value(style, "arrow_colors")
    for name, token in colors.items():
        if token == color:
            return f"url(#{_scoped_id(scope, MARKER_IDS.get(name, 'arrowA'))})"
    return f"url(#{_scoped_id(scope, 'arrowA')})"


def estimate_label_bounds(x: float, y: float, text: str, font_size: float = 12.0) -> Bounds:
    raw_str = str(text)
    lines = raw_str.split("\\n") if "\\n" in raw_str else raw_str.split("\n")
    width = max(24.0, _measure_text_px(text, font_size) + font_size * 0.9)
    line_h = font_size * 1.25
    height = len(lines) * line_h + 4.0
    return rectangle_bounds(x - width / 2, y - height / 2, width, height)


def render_label_badge(x: float, y: float, text: str, style: Dict[str, object], label_style: str = "offset") -> str:
    font_size = to_float(style.get("_arrow_label_size", 12.0))
    raw_str = str(text)
    lines = raw_str.split("\\n") if "\\n" in raw_str else raw_str.split("\n")
    width = round(max(24.0, _measure_text_px(text, font_size) + font_size * 0.9), 2)
    line_dy = round(font_size * 1.2, 2)
    height = round(len(lines) * line_dy + 4.0, 2)

    parts: List[str] = []
    if label_style == "badge":
        bg = style_value(style, "arrow_label_bg")
        opacity = style_value(style, "arrow_label_opacity")
        rx = 3 if font_size <= 9.0 else 5
        parts.append(
            f'  <rect x="{round(x - width / 2, 2)}" y="{round(y - height / 2 + 1, 2)}" '
            f'width="{width}" height="{height}" rx="{rx}" fill="{bg}" opacity="{opacity}"/>'
        )

    parts.append(render_multiline_text(text, round(x, 2), round(y + font_size * 0.32, 2), "middle", "arrow-label", line_dy))
    return "\n".join(parts)


def rectangle_bounds(x: float, y: float, width: float, height: float) -> Bounds:
    return (x, y, x + width, y + height)


def bounds_intersect(a: Bounds, b: Bounds, padding: float = 0.0) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return not (
        ax2 + padding <= bx1
        or bx2 + padding <= ax1
        or ay2 + padding <= by1
        or by2 + padding <= ay1
    )


def section_header_text(container: Dict[str, object], style: Dict[str, object]) -> str:
    if container.get("header_text"):
        text = str(container.get("header_text", ""))
    else:
        label = str(container.get("label", ""))
        prefix = str(container.get("header_prefix", "")).strip()
        separator = str(container.get("header_separator", " // " if prefix else ""))
        text = f"{prefix}{separator}{label}" if prefix else label
    if style_value(style, "section_upper") and not container.get("preserve_case"):
        text = text.upper()
    return text


def _resolve_side_label_placement(
    container: Dict[str, object],
    node_visuals: Sequence[Bounds],
    *,
    is_journal: bool = False,
) -> Optional[Tuple[float, float, str, float, Bounds]]:
    side_label = str(container.get("side_label", "")).strip()
    if not side_label:
        return None
    x = to_float(container["x"])
    y = to_float(container["y"])
    height = to_float(container["height"])
    side_size = to_float(container.get("side_label_size", 8.0 if is_journal else 14.0))
    side_x = to_float(container.get("side_label_x", max(12 if is_journal else 28, x - 14)))
    side_y = to_float(container.get("side_label_y", y + height / 2))
    anchor = str(container.get("side_label_anchor", "end"))
    tw = _measure_text_px(side_label, side_size)

    def box_for(sx: float, sy: float, anc: str) -> Bounds:
        if anc == "start":
            return (sx, sy - side_size * 0.7, sx + tw, sy + side_size * 0.5)
        if anc == "middle":
            return (sx - tw / 2, sy - side_size * 0.7, sx + tw / 2, sy + side_size * 0.5)
        return (sx - tw, sy - side_size * 0.7, sx, sy + side_size * 0.5)

    cand_box = box_for(side_x, side_y, anchor)
    if any(bounds_intersect(cand_box, nb, 3.0) for nb in node_visuals):
        # Relocate into the container's top-left header lane so nodes never occlude it
        alt_x = x + (8.0 if is_journal else 16.0)
        alt_y = y + (10.0 if is_journal else 18.0)
        alt_box = box_for(alt_x, alt_y, "start")
        if not any(bounds_intersect(alt_box, nb, 1.0) for nb in node_visuals):
            return (alt_x, alt_y, "start", side_size, alt_box)
    return (side_x, side_y, anchor, side_size, cand_box)


def render_section(
    container: Dict[str, object],
    style: Dict[str, object],
    node_visuals: Sequence[Bounds] = (),
    *,
    is_journal: bool = False,
) -> str:
    x = to_float(container["x"])
    y = to_float(container["y"])
    width = to_float(container["width"])
    height = to_float(container["height"])
    default_rx = 3 if is_journal else (14 if style_value(style, "name") != "Notion Clean" else 4)
    rx = to_float(container.get("rx", default_rx))
    fill = str(container.get("fill", style_value(style, "section_fill")))
    stroke = str(container.get("stroke", style_value(style, "section_stroke")))
    dash = str(container.get("stroke_dasharray", style_value(style, "section_dash")))
    sw = 0.8 if is_journal else 1.3
    label = section_header_text(container, style)
    subtitle = str(container.get("subtitle", ""))
    lines = [f'  <rect x="{round(x, 2)}" y="{round(y, 2)}" width="{round(width, 2)}" height="{round(height, 2)}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"']
    if dash:
        lines[-1] += f' stroke-dasharray="{dash}"'
    lines[-1] += "/>"
    if label:
        sec_fs = to_float(style.get("_section_size", 13.0))
        pad_x = 8.0 if is_journal else 16.0
        lbl_y = y + (11.0 if is_journal else 19.0)
        lbl_box = (x + pad_x, lbl_y - sec_fs, x + pad_x + _measure_text_px(label, sec_fs), lbl_y + 3.0)
        if any(bounds_intersect(lbl_box, nb, 5.0 if is_journal else 14.0) for nb in node_visuals):
            lbl_y = y - (4.0 if is_journal else 7.0)
        lines.append(f'  <text x="{round(x + pad_x, 2)}" y="{round(lbl_y, 2)}" class="section">{_format_rich_inline(label)}</text>')
        if subtitle:
            lines.append(f'  <text x="{round(x + pad_x, 2)}" y="{round(lbl_y + sec_fs * 1.35, 2)}" class="section-sub">{_format_rich_inline(subtitle)}</text>')
    side_resolved = _resolve_side_label_placement(container, node_visuals, is_journal=is_journal)
    if side_resolved is not None:
        sx, sy, anc, ssize, _ = side_resolved
        side_label = str(container.get("side_label", "")).strip()
        side_fill = str(container.get("side_label_fill", style_value(style, "text_secondary")))
        side_weight = str(container.get("side_label_weight", "600"))
        lines.append(
            f'  <text x="{round(sx, 2)}" y="{round(sy, 2)}" text-anchor="{anc}" dominant-baseline="middle" '
            f'font-size="{ssize}" font-weight="{side_weight}" fill="{side_fill}">{_format_rich_inline(side_label)}</text>'
        )
    return "\n".join(lines)


def container_header_bounds(
    container: Dict[str, object],
    node_visuals: Sequence[Bounds] = (),
    *,
    is_journal: bool = False,
) -> Optional[Bounds]:
    label = str(container.get("header_text", "") or container.get("label", "")).strip()
    subtitle = str(container.get("subtitle", "")).strip()
    if not label and not subtitle:
        return None
    x = to_float(container["x"])
    y = to_float(container["y"])
    sec_fs = 8.0 if is_journal else 13.0
    pad_x = 8.0 if is_journal else 16.0
    lbl_y = y + (11.0 if is_journal else 19.0)
    raw_tw = _measure_text_px(label, sec_fs)
    lbl_box = (x + pad_x, lbl_y - sec_fs, x + pad_x + raw_tw, lbl_y + 3.0)
    if node_visuals and any(bounds_intersect(lbl_box, nb, 5.0 if is_journal else 14.0) for nb in node_visuals):
        lbl_y = y - (4.0 if is_journal else 7.0)
        return (x + pad_x - 2.0, lbl_y - sec_fs - 1.0, x + pad_x + raw_tw + 4.0, lbl_y + 3.0)
    label_w = raw_tw + (18.0 if is_journal else 32.0)
    width = min(to_float(container["width"]) - 8.0, max(48.0, label_w))
    header_height = to_float(container.get("header_height", (22 if subtitle else 14) if is_journal else (44 if subtitle else 24)))
    return rectangle_bounds(x + 4, y + 2, max(20.0, width), header_height)


def label_position_candidates(points: Sequence[Point], *, is_journal: bool = False) -> List[Point]:
    segments = list(zip(points, points[1:]))
    if not segments:
        return [points[0]]
    ranked_segments = sorted(
        segments,
        key=lambda seg: abs(seg[0][0] - seg[1][0]) + abs(seg[0][1] - seg[1][1]),
        reverse=True,
    )
    min_seg = 16.0 if is_journal else 30.0
    off1 = 9.0 if is_journal else 15.0
    off2 = 16.0 if is_journal else 26.0
    candidates: List[Point] = []
    for (x1, y1), (x2, y2) in ranked_segments:
        length = abs(x1 - x2) + abs(y1 - y2)
        if length < min_seg:
            continue
        mx = (x1 + x2) / 2
        my = (y1 + y2) / 2
        if abs(y1 - y2) < 1e-6:
            candidates.extend([(mx, my - off1), (mx, my + off1), (mx, my - off2), (mx, my + off2), (mx, my)])
        elif abs(x1 - x2) < 1e-6:
            candidates.extend([(mx, my), (mx - off1 * 1.2, my), (mx + off1 * 1.2, my), (mx - off2 * 1.2, my), (mx + off2 * 1.2, my)])
        else:
            candidates.extend([(mx, my - off1), (mx, my + off1), (mx, my)])
    return candidates or [choose_label_position(points)]


def choose_label_position_avoiding(
    points: Sequence[Point],
    text: str,
    occupied: Sequence[Bounds],
    *,
    font_size: float = 12.0,
    canvas_width: Optional[float] = None,
    is_journal: bool = False,
) -> Point:
    margin = 6.0 if is_journal else 10.0
    for candidate in label_position_candidates(points, is_journal=is_journal):
        cx, cy = candidate
        label_box = estimate_label_bounds(cx, cy, text, font_size)
        if canvas_width is not None:
            half_w = (label_box[2] - label_box[0]) / 2.0
            cx = min(max(cx, half_w + margin), max(half_w + margin, canvas_width - half_w - margin))
            label_box = estimate_label_bounds(cx, cy, text, font_size)
        if not any(bounds_intersect(label_box, other, 2.0 if is_journal else 4.0) for other in occupied):
            return (cx, cy)
    fallback_x, fallback_y = choose_label_position(points)
    if canvas_width is not None:
        fb_box = estimate_label_bounds(fallback_x, fallback_y, text, font_size)
        half_w = (fb_box[2] - fb_box[0]) / 2.0
        fallback_x = min(max(fallback_x, half_w + margin), max(half_w + margin, canvas_width - half_w - margin))
    return (fallback_x, fallback_y)


def legend_layout(
    data: Dict[str, object],
    legend: Sequence[Dict[str, object]],
    width: float,
    height: float,
    *,
    style: Optional[Dict[str, object]] = None,
    avoid_obstacles: Sequence[Bounds] = (),
    is_journal: bool = False,
) -> Optional[Tuple[float, float, Bounds]]:
    if not legend:
        return None
    leg_fs = to_float((style or {}).get("_legend_size", 8.0 if is_journal else 12.0))
    row_step = 12.0 if is_journal else max(20.0, leg_fs * 1.65)
    line_len = 18.0 if is_journal else 30.0
    margin = 14.0 if is_journal else 42.0
    max_label_px = max((_measure_text_px(item.get("label", ""), leg_fs) for item in legend), default=48.0)
    block_width = line_len + (8.0 if is_journal else 14.0) + max_label_px + 12.0
    block_height = len(legend) * row_step + 4.0
    position = str(data.get("legend_position", "bottom-left"))

    default_x = margin
    default_y = height - (block_height + (14.0 if is_journal else 28.0))
    if position == "bottom-right":
        default_x = max(margin, width - block_width - margin)
    elif position == "top-right":
        default_x = max(margin, width - block_width - margin)
        default_y = 32.0 if is_journal else 96.0
    elif position == "top-left":
        default_y = 32.0 if is_journal else 96.0

    x = to_float(data.get("legend_x", default_x))
    y = to_float(data.get("legend_y", default_y))
    if x + block_width > width - margin * 0.5:
        x = max(margin, width - block_width - margin)

    def make_box(lx: float, ly: float) -> Bounds:
        pad = 6.0 if is_journal else 12.0
        return rectangle_bounds(lx - pad, ly - leg_fs - 4.0, block_width + pad * 2, block_height + pad * 1.5)

    box = make_box(x, y)
    if avoid_obstacles and any(bounds_intersect(box, obs, 4.0) for obs in avoid_obstacles):
        max_obs_bottom = max(
            (obs[3] for obs in avoid_obstacles if bounds_intersect((box[0], -1e9, box[2], 1e9), obs, 4.0)),
            default=y,
        )
        y = max(y, max_obs_bottom + (14.0 if is_journal else 26.0))
        box = make_box(x, y)
    return (x, y, box)


def footer_layout(data: Dict[str, object], width: float, height: float, *, style: Optional[Dict[str, object]] = None, is_journal: bool = False) -> Optional[Tuple[float, float, Bounds]]:
    text = str(data.get("footer", "")).strip()
    if not text:
        return None
    fn_fs = to_float((style or {}).get("_footnote_size", 7.5 if is_journal else 12.0))
    margin = 14.0 if is_journal else 42.0
    footer_width = max(60.0, _measure_text_px(text, fn_fs) + 8.0)
    x = to_float(data.get("footer_x", margin))
    y = to_float(data.get("footer_y", height - (8.0 if is_journal else 16.0)))
    position = str(data.get("footer_position", "bottom-left"))
    if position == "bottom-right":
        x = to_float(data.get("footer_x", max(margin, width - footer_width - margin)))
    return (x, y, rectangle_bounds(x, y - fn_fs, footer_width, fn_fs + 4.0))


def render_tags(node: Dict[str, object], x: float, y: float, style: Dict[str, object], *, max_width: float = 9999.0, is_journal: bool = False) -> List[str]:
    tags = node.get("tags", [])
    if not tags:
        return []
    tag_fs = 7.0 if is_journal else (13.0 if to_float(style.get("_node_sub_size", 12)) >= 14 else 11.0)
    tag_h = 11.0 if is_journal else (18.0 if tag_fs >= 13 else 16.0)
    pad_x = 8.0 if is_journal else 14.0
    gap = 4.0 if is_journal else 8.0
    cursor_x = x
    lines = []
    for tag in tags:
        raw_lbl = str(tag.get("label", ""))
        width = round(max(32.0 if is_journal else 54.0, _measure_text_px(raw_lbl, tag_fs) + pad_x), 2)
        if cursor_x + width > x + max_width and cursor_x > x:
            break
        fill = tag.get("fill", "#eff6ff")
        stroke = tag.get("stroke", "#bfdbfe")
        text_fill = tag.get("text_fill", style_value(style, "arrow_colors")["read"])
        lines.append(
            f'  <rect x="{round(cursor_x, 2)}" y="{round(y, 2)}" width="{width}" height="{tag_h}" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="0.9"/>'
        )
        lines.append(
            f'  <text x="{round(cursor_x + width / 2, 2)}" y="{round(y + tag_h * 0.74, 2)}" text-anchor="middle" font-size="{tag_fs}" font-weight="500" fill="{text_fill}">{_format_rich_inline(raw_lbl)}</text>'
        )
        cursor_x += width + gap
    return lines


def _fit_node_title(
    title: str,
    inner_w: float,
    base_fs: float,
    *,
    min_fs: float,
    allow_wrap: bool = True,
) -> Tuple[str, Optional[float], int]:
    """Fit node label within inner_w via slight font step-down first, then clean wrapping."""
    if not title:
        return title, None, 1
    if "\n" in title or "\\n" in title:
        raw_lines = title.split("\\n") if "\\n" in title else title.split("\n")
        re_wrapped: List[str] = []
        for ln in raw_lines:
            if allow_wrap and _measure_text_px(ln, min_fs) > inner_w:
                re_wrapped.extend(_wrap_for_box(ln, inner_w, min_fs, max_lines=2))
            else:
                re_wrapped.append(ln)
        widest = max((_measure_text_px(ln, base_fs) for ln in re_wrapped), default=0.0)
        if widest <= inner_w:
            return "\n".join(re_wrapped), None, len(re_wrapped)
        scaled = max(6.2 if min_fs < 9.0 else min_fs * 0.85, base_fs * (inner_w / max(widest, 1e-6)))
        return "\n".join(re_wrapped), round(scaled, 2), len(re_wrapped)
    est = _measure_text_px(title, base_fs)
    if est <= inner_w:
        return title, None, 1
    # Try stepping down to min_fs before breaking single-line phrases
    scaled_fs = max(min_fs, inner_w / max(est / base_fs, 1e-6))
    if _measure_text_px(title, scaled_fs) <= inner_w * 1.02:
        return title, round(scaled_fs, 2), 1
    if not allow_wrap:
        widest = _measure_text_px(title, min_fs)
        hard_fs = max(6.2, min_fs * (inner_w / widest)) if widest > inner_w and widest > 0 else min_fs
        return title, round(hard_fs, 2), 1
    max_ln = 3 if inner_w < 95.0 else 2
    wrapped_lines = _wrap_for_box(title, inner_w, scaled_fs, max_lines=max_ln)
    widest_wrapped = max((_measure_text_px(ln, scaled_fs) for ln in wrapped_lines), default=0.0)
    if widest_wrapped > inner_w and widest_wrapped > 0:
        scaled_fs = max(6.2, scaled_fs * (inner_w / widest_wrapped))
    return "\n".join(wrapped_lines), (round(scaled_fs, 2) if abs(scaled_fs - base_fs) > 0.3 else None), len(wrapped_lines)


def render_rect_node(
    node: Dict[str, object],
    style: Dict[str, object],
    kind: str,
    *,
    scope: str = "",
    profile_name: str = "standalone",
) -> str:
    is_journal = profile_name.startswith("journal")
    x = to_float(node["x"])
    y = to_float(node["y"])
    width = to_float(node.get("width", 96 if is_journal else 180))
    height = to_float(node.get("height", 36 if is_journal else 76))
    rx = to_float(node.get("rx", style_value(style, "node_radius")))
    fill = str(node.get("fill", style_value(style, "node_fill")))
    stroke = str(node.get("stroke", style_value(style, "node_stroke")))
    default_sw = 0.9 if is_journal else (2.0 if kind != "rect" else 1.6)
    stroke_width = to_float(node.get("stroke_width", default_sw))
    filter_attr = ""
    if profile_name == "standalone":
        node_shadow = node.get("filter")
        if node_shadow:
            filter_attr = f' filter="url(#{_scoped_id(scope, str(node_shadow))})"'
        elif node.get("glow"):
            glow_map = {"blue": "glowBlue", "purple": "glowPurple", "green": "glowGreen", "orange": "glowOrange"}
            glow_id = glow_map.get(str(node.get("glow")))
            if glow_id:
                filter_attr = f' filter="url(#{_scoped_id(scope, glow_id)})"'
        elif style_value(style, "node_shadow") and not node.get("flat", False):
            raw_sh = str(style_value(style, "node_shadow"))
            if scope and raw_sh.startswith("url(#"):
                raw_sh = f"url(#{_scoped_id(scope, raw_sh[5:-1])})"
            filter_attr = f' filter="{raw_sh}"'

    title = str(node.get("label", ""))
    subtitle = str(node.get("sublabel", ""))
    type_label = str(node.get("type_label", "")).strip()
    accent_fill = node.get("accent_fill")
    lines: List[str] = []

    if kind == "double_rect":
        inset_d = 3.0 if is_journal else 5.5
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>'
        )
        lines.append(
            f'  <rect x="{round(x + inset_d, 2)}" y="{round(y + inset_d, 2)}" width="{round(max(4.0, width - 2 * inset_d), 2)}" height="{round(max(4.0, height - 2 * inset_d), 2)}" rx="{max(rx - 2, 1.5)}" fill="none" stroke="{stroke}" stroke-width="{max(0.6, stroke_width * 0.65)}" opacity="0.65"/>'
        )
    elif kind == "terminal":
        hdr_h = 10.0 if is_journal else 18.0
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>'
        )
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{hdr_h}" rx="{rx}" fill="{node.get("header_fill", "#1f2937")}" opacity="0.95"/>'
        )
        header_colors = node.get("header_dots", ["#ef4444", "#f59e0b", "#10b981"])
        dot_r = 2.0 if is_journal else 3.8
        for idx, color in enumerate(header_colors):
            lines.append(f'  <circle cx="{round(x + (8 if is_journal else 15) + idx * (7 if is_journal else 13), 2)}" cy="{round(y + hdr_h / 2, 2)}" r="{dot_r}" fill="{color}"/>')
        p_fs = 12 if is_journal else 24
        lines.append(
            f'  <text x="{round(x + (10 if is_journal else 18), 2)}" y="{round(y + hdr_h + p_fs + 2, 2)}" font-size="{p_fs}" font-weight="700" fill="{node.get("prompt_fill", "#10b981")}">$</text>'
        )
    elif kind == "document":
        fold = min(10 if is_journal else 18, width * 0.18, height * 0.22)
        path = (
            f"M {x} {y} L {x + width - fold} {y} L {x + width} {y + fold} "
            f"L {x + width} {y + height} L {x} {y + height} Z"
        )
        lines.append(f'  <path d="{path}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>')
        lines.append(f'  <path d="M {x + width - fold} {y} L {x + width - fold} {y + fold} L {x + width} {y + fold}" fill="none" stroke="{stroke}" stroke-width="{stroke_width}"/>')
        rule_step = 7 if is_journal else 14
        for idx in range(3):
            line_y = y + (12 if is_journal else 26) + idx * rule_step
            if line_y < y + height - 6:
                lines.append(
                    f'  <line x1="{x + (8 if is_journal else 18)}" y1="{line_y}" x2="{x + width - (12 if is_journal else 26)}" y2="{line_y}" stroke="{node.get("line_stroke", stroke)}" stroke-opacity="0.45" stroke-width="1"/>'
                )
    elif kind == "folder":
        tab_w = min(28 if is_journal else 54, width * 0.34)
        tab_h = 8 if is_journal else 16
        path = (
            f"M {x} {y + tab_h} L {x + tab_w * 0.4} {y + tab_h} L {x + tab_w * 0.58} {y} "
            f"L {x + tab_w} {y} L {x + width} {y} L {x + width} {y + height} L {x} {y + height} Z"
        )
        lines.append(f'  <path d="{path}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>')
    elif kind == "hexagon":
        inset = min(12 if is_journal else 22, width * 0.22)
        path = (
            f"M {x + inset} {y} L {x + width - inset} {y} L {x + width} {y + height / 2} "
            f"L {x + width - inset} {y + height} L {x + inset} {y + height} L {x} {y + height / 2} Z"
        )
        lines.append(f'  <path d="{path}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>')
    elif kind == "speech":
        tail = 8 if is_journal else 15
        path = (
            f"M {x + rx} {y} L {x + width - rx} {y} Q {x + width} {y} {x + width} {y + rx} "
            f"L {x + width} {y + height - rx} Q {x + width} {y + height} {x + width - rx} {y + height} "
            f"L {x + 24} {y + height} L {x + 12} {y + height + tail} L {x + 16} {y + height} "
            f"L {x + rx} {y + height} Q {x} {y + height} {x} {y + height - rx} "
            f"L {x} {y + rx} Q {x} {y} {x + rx} {y} Z"
        )
        lines.append(f'  <path d="{path}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>')
    elif kind == "circle_cluster":
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>'
        )
        r = min(width, height) * 0.18
        centers = [(x + width * 0.34, y + height * 0.34), (x + width * 0.52, y + height * 0.28), (x + width * 0.66, y + height * 0.34)]
        for ccx, ccy in centers:
            lines.append(f'  <circle cx="{round(ccx, 2)}" cy="{round(ccy, 2)}" r="{round(r, 2)}" fill="{fill}" fill-opacity="0.6" stroke="{stroke}" stroke-opacity="0.45" stroke-width="1.2"/>')
    else:
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>'
        )

    if accent_fill and kind == "icon_box":
        lines.append(
            f'  <rect x="{x + 12}" y="{y + 12}" width="{width - 24}" height="{height - 24}" rx="{max(rx - 4, 4)}" fill="{accent_fill}" opacity="0.9"/>'
        )

    base_title_fs = to_float(style.get("_node_title_size", 9.3 if is_journal else 18.0))
    min_title_fs = 7.5 if is_journal else (14.0 if profile_name == "web-slide" else 13.5)
    sub_fs = to_float(style.get("_node_sub_size", 8.0 if is_journal else 12.0))
    type_fs = to_float(style_value(style, "type_label_size"))

    if kind == "user_avatar":
        circle_fill = node.get("icon_fill", "#dbeafe")
        icon_stroke = node.get("icon_stroke", stroke)
        av_r = min(9.0 if is_journal else 14.0, height * 0.30, width * 0.18)
        cx = x + av_r + (6.0 if is_journal else 10.0)
        cy = y + height / 2
        lines.append(f'  <circle cx="{round(cx, 2)}" cy="{round(cy, 2)}" r="{round(av_r, 2)}" fill="{circle_fill}" stroke="{icon_stroke}" stroke-width="1.4"/>')
        lines.append(f'  <circle cx="{round(cx, 2)}" cy="{round(cy - av_r * 0.28, 2)}" r="{round(av_r * 0.28, 2)}" fill="{icon_stroke}"/>')
        lines.append(f'  <path d="M {round(cx - av_r * 0.55, 2)} {round(cy + av_r * 0.58, 2)} Q {round(cx, 2)} {round(cy + av_r * 0.1, 2)} {round(cx + av_r * 0.55, 2)} {round(cy + av_r * 0.58, 2)}" fill="none" stroke="{icon_stroke}" stroke-width="1.6"/>')
        text_left = cx + av_r + (6.0 if is_journal else 8.0)
        avail_w = max(24.0, x + width - text_left - 6.0)
        fitted_title, fs_override, _ = _fit_node_title(title, avail_w, base_title_fs, min_fs=min_title_fs, allow_wrap=False)
        lines.append(render_multiline_text(fitted_title, text_left, cy + (fs_override or base_title_fs) * 0.32, "start", "node-title", (fs_override or base_title_fs) * 1.15, font_size_override=fs_override))
        if subtitle:
            lines.append(render_multiline_text(subtitle, text_left, cy + (fs_override or base_title_fs) * 1.2, "start", "node-sub", sub_fs * 1.15))
        return "\n".join(lines)

    if kind == "bot":
        cx = x + width / 2
        cy = y + height / 2 + 2
        scale_b = 0.45 if is_journal else 0.78
        bw = 76 * scale_b
        body_fill = node.get("body_fill", "#1e293b")
        accent = node.get("accent_fill", "#34d399")
        lines.append(f'  <rect x="{round(cx - bw / 2, 2)}" y="{round(cy - bw * 0.42, 2)}" width="{round(bw, 2)}" height="{round(bw * 0.92, 2)}" rx="{round(14 * scale_b, 1)}" fill="{body_fill}" stroke="{stroke}" stroke-width="{stroke_width}"{filter_attr}/>')
        lines.append(f'  <circle cx="{round(cx - bw * 0.16, 2)}" cy="{round(cy - bw * 0.08, 2)}" r="{round(4 * scale_b, 1)}" fill="{accent}"/>')
        lines.append(f'  <circle cx="{round(cx + bw * 0.16, 2)}" cy="{round(cy - bw * 0.08, 2)}" r="{round(4 * scale_b, 1)}" fill="{accent}"/>')
        title_y = y + height + (11 if is_journal else 20)
        lines.append(render_multiline_text(title, cx, title_y, "middle", "node-title", base_title_fs * 1.15))
        if subtitle:
            lines.append(render_multiline_text(subtitle, cx, title_y + (10 if is_journal else 18), "middle", "node-sub", sub_fs * 1.15))
        return "\n".join(lines)

    if kind in {"document", "folder"}:
        cx = x + width / 2
        title_y = y + height + (11 if is_journal else 21)
        lines.append(render_multiline_text(title, cx, title_y, "middle", "node-title", base_title_fs * 1.15))
        if subtitle:
            lines.append(render_multiline_text(subtitle, cx, title_y + (10 if is_journal else 17), "middle", "node-sub", sub_fs * 1.15))
        if node.get("tags"):
            lines.extend(render_tags(node, x + 8, title_y + (18 if is_journal else 30), style, is_journal=is_journal))
        return "\n".join(lines)

    if kind == "terminal":
        cx = x + width / 2
        inner_w = max(32.0, width - (16.0 if is_journal else 24.0))
        fitted_title, fs_override, _ = _fit_node_title(title, inner_w, base_title_fs, min_fs=min_title_fs, allow_wrap=False)
        lines.append(render_multiline_text(fitted_title, cx, y + height - (8 if is_journal else 14), "middle", "node-title", base_title_fs, font_size_override=fs_override))
        if subtitle:
            lines.append(render_multiline_text(subtitle, cx, y + height + (10 if is_journal else 18), "middle", "node-sub", sub_fs * 1.15))
        return "\n".join(lines)

    # Standard / double_rect / hexagon / speech / circle_cluster vertical stack
    pad_side = (24.0 if kind == "hexagon" else 12.0) if is_journal else (44.0 if kind == "hexagon" else (26.0 if kind == "double_rect" else 20.0))
    inner_w = max(28.0, width - pad_side)
    allow_wrap = height >= (34.0 if is_journal else 62.0)
    fitted_title, fs_override, n_lines = _fit_node_title(title, inner_w, base_title_fs, min_fs=min_title_fs, allow_wrap=allow_wrap)
    eff_title_fs = fs_override or base_title_fs
    line_dy = round(eff_title_fs * 1.15, 2)

    has_tags = bool(node.get("tags"))
    cx = x + width / 2

    if kind == "circle_cluster":
        title_y = y + height * 0.68
        lines.append(render_multiline_text(fitted_title, cx, title_y, "middle", "node-title", line_dy, font_size_override=fs_override))
        if subtitle:
            lines.append(render_multiline_text(subtitle, cx, title_y + (10 if is_journal else 18), "middle", "node-sub", sub_fs * 1.15))
        return "\n".join(lines)

    if type_label:
        type_y = y + (max(9.5, height * 0.24) if is_journal else (13.0 if height < 50 else (15.5 if height <= 58 else 18.0)))
        lines.append(f'  <text x="{round(cx, 2)}" y="{round(type_y, 2)}" text-anchor="middle" class="node-type">{_format_rich_inline(type_label)}</text>')
        top_band = type_y + (4.0 if is_journal else 6.0)
    else:
        top_band = y + (4.0 if is_journal else 8.0)

    bottom_band = y + height - ((16.0 if is_journal else 24.0) if has_tags else (4.0 if is_journal else 8.0))
    avail_h = max(eff_title_fs, bottom_band - top_band)

    if subtitle:
        wrapped_sub_lines = _wrap_for_box(subtitle, inner_w, sub_fs, max_lines=3 if is_journal else 2)
        max_sub_w = max((_measure_text_px(ln, sub_fs) for ln in wrapped_sub_lines), default=0.0)
        sub_fs_ov: Optional[float] = None
        eff_sub_fs = sub_fs
        if max_sub_w > inner_w and max_sub_w > 0:
            eff_sub_fs = max(6.5 if is_journal else 11.0, sub_fs * (inner_w / max_sub_w))
            sub_fs_ov = round(eff_sub_fs, 2)
        wrapped_sub = "\n".join(wrapped_sub_lines)
        sub_lines = len(wrapped_sub_lines)
        gap_ts = 2.0 if (is_journal or height <= 62.0) else 6.0
        if height <= 62.0 and type_label and not is_journal:
            eff_title_fs = min(eff_title_fs, 15.5)
            fs_override = round(eff_title_fs, 2)
            line_dy = round(eff_title_fs * 1.12, 2)
            eff_sub_fs = min(eff_sub_fs, 11.0)
            sub_fs_ov = round(eff_sub_fs, 2)
            top_band = type_y + 2.5
            bottom_band = y + height - (18.0 if has_tags else 4.0)
            avail_h = max(eff_title_fs, bottom_band - top_band)
        total_block = n_lines * eff_title_fs + sub_lines * (eff_sub_fs * 1.12) + gap_ts
        block_top = top_band + max(0.0, (avail_h - total_block) / 2.0)
        title_y = block_top + eff_title_fs * 0.80 + (n_lines - 1) * line_dy / 2.0
        sub_y = block_top + n_lines * line_dy + gap_ts + eff_sub_fs * 0.78 + (sub_lines - 1) * (eff_sub_fs * 1.12) / 2.0
        lines.append(render_multiline_text(fitted_title, cx, title_y, "middle", "node-title", line_dy, font_size_override=fs_override))
        lines.append(render_multiline_text(wrapped_sub, cx, sub_y, "middle", "node-sub", round(eff_sub_fs * 1.12, 2), font_size_override=sub_fs_ov))
    else:
        if height < 50 and type_label and not is_journal:
            eff_compact = min(eff_title_fs, 15.0)
            fs_override = eff_compact
            title_y = y + height - 10.0
        else:
            title_y = top_band + avail_h / 2.0 + eff_title_fs * 0.30
        lines.append(render_multiline_text(fitted_title, cx, title_y, "middle", "node-title", line_dy, font_size_override=fs_override))

    if has_tags:
        tag_y = y + height - (13.0 if is_journal else 21.0)
        lines.extend(render_tags(node, x + (8.0 if is_journal else 16.0), tag_y, style, max_width=width - (16.0 if is_journal else 28.0), is_journal=is_journal))

    return "\n".join(lines)


def render_semantic_node(
    node: Dict[str, object],
    style: Dict[str, object],
    kind: str,
    *,
    profile_name: str = "standalone",
) -> str:
    """Render diagram-semantic shapes instead of flattening them to rectangles."""
    is_journal = profile_name.startswith("journal")
    x = to_float(node["x"])
    y = to_float(node["y"])
    width = to_float(node.get("width", (16 if is_journal else 100) if kind in {"circle", "initial", "final"} else (92 if is_journal else 180)))
    height = to_float(node.get("height", (16 if is_journal else 100) if kind in {"circle", "initial", "final"} else (34 if is_journal else 76)))
    if "r" in node and kind in {"circle", "initial", "final"}:
        width = height = 2 * to_float(node["r"])
    fill = str(node.get("fill", style_value(style, "node_fill")))
    stroke = str(node.get("stroke", style_value(style, "node_stroke")))
    stroke_width = to_float(node.get("stroke_width", 0.9 if is_journal else 1.8))
    label = str(node.get("label", ""))
    subtitle = str(node.get("sublabel", ""))
    cx = x + width / 2
    cy = y + height / 2
    base_title_fs = to_float(style.get("_node_title_size", 9.3 if is_journal else 18.0))
    min_title_fs = 7.5 if is_journal else (14.0 if profile_name == "web-slide" else 13.0)
    sub_fs = to_float(style.get("_node_sub_size", 8.0 if is_journal else 12.0))
    lines: List[str] = []

    if kind in {"diamond", "milestone"}:
        points = f"{round(cx, 2)},{round(y, 2)} {round(x + width, 2)},{round(cy, 2)} {round(cx, 2)},{round(y + height, 2)} {round(x, 2)},{round(cy, 2)}"
        lines.append(
            f'  <polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
    elif kind in {"circle", "ellipse", "use-case"}:
        lines.append(
            f'  <ellipse cx="{round(cx, 2)}" cy="{round(cy, 2)}" rx="{round(width / 2, 2)}" ry="{round(height / 2, 2)}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
    elif kind == "terminator":
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{round(height / 2, 2)}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
    elif kind == "actor":
        head_r = min(width * 0.13, height * 0.13, 8 if is_journal else 15)
        head_y = y + head_r + 2
        body_top = head_y + head_r
        body_bottom = y + height * 0.7
        arm_y = y + height * 0.42
        lines.extend(
            [
                f'  <circle cx="{round(cx, 2)}" cy="{round(head_y, 2)}" r="{round(head_r, 2)}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
                f'  <line x1="{round(cx, 2)}" y1="{round(body_top, 2)}" x2="{round(cx, 2)}" y2="{round(body_bottom, 2)}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
                f'  <line x1="{round(x + width * 0.24, 2)}" y1="{round(arm_y, 2)}" x2="{round(x + width * 0.76, 2)}" y2="{round(arm_y, 2)}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
                f'  <line x1="{round(cx, 2)}" y1="{round(body_bottom, 2)}" x2="{round(x + width * 0.28, 2)}" y2="{round(y + height * 0.9, 2)}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
                f'  <line x1="{round(cx, 2)}" y1="{round(body_bottom, 2)}" x2="{round(x + width * 0.72, 2)}" y2="{round(y + height * 0.9, 2)}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
            ]
        )
    elif kind == "entity":
        attributes = node.get("attributes", [])
        header_height = min(18.0 if is_journal else 32.0, max(14.0 if is_journal else 24.0, height * 0.28))
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="2" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
        lines.append(
            f'  <line x1="{x}" y1="{round(y + header_height, 2)}" x2="{x + width}" y2="{round(y + header_height, 2)}" '
            f'stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
        fitted_lbl, fs_ov, _ = _fit_node_title(label, max(28.0, width - 12.0), base_title_fs, min_fs=min_title_fs, allow_wrap=False)
        lines.append(render_multiline_text(fitted_lbl, cx, y + header_height / 2 + (fs_ov or base_title_fs) * 0.32, "middle", "node-title", base_title_fs, font_size_override=fs_ov))
        if attributes:
            row_height = max(10.0 if is_journal else 15.0, (height - header_height) / max(len(attributes), 1))
            pad_left = 5.0 if is_journal else 10.0
            for index, raw_attribute in enumerate(attributes):
                if isinstance(raw_attribute, str):
                    attribute_text = raw_attribute
                else:
                    name = str(raw_attribute.get("name", raw_attribute.get("label", "")))
                    attr_type = str(raw_attribute.get("type", "")).strip()
                    key = str(raw_attribute.get("key", "")).strip().upper()
                    if not key:
                        key = "PK" if raw_attribute.get("pk") else "FK" if raw_attribute.get("fk") else ""
                    prefix = f"{key} " if key else ""
                    attribute_text = f"{prefix}{name}{(' : ' + attr_type) if attr_type else ''}"
                row_y = y + header_height + row_height * index
                if index:
                    lines.append(
                        f'  <line x1="{x}" y1="{round(row_y, 2)}" x2="{x + width}" y2="{round(row_y, 2)}" '
                        f'stroke="{stroke}" stroke-opacity="0.35" stroke-width="0.8"/>'
                    )
                lines.append(
                    f'  <text x="{round(x + pad_left, 2)}" y="{round(row_y + row_height * 0.68, 2)}" class="node-sub">'
                    f'{_format_rich_inline(attribute_text)}</text>'
                )
        elif subtitle:
            lines.append(render_multiline_text(subtitle, cx, y + header_height + sub_fs * 1.4, "middle", "node-sub", sub_fs * 1.15))
        return "\n".join(lines)
    elif kind in {"state", "participant", "timeline-event"}:
        radius = (8 if is_journal else 16) if kind == "state" else (3 if is_journal else 6)
        lines.append(
            f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
        if kind == "state" and subtitle:
            divider_y = y + min(18 if is_journal else 32, height * 0.42)
            lines.append(
                f'  <line x1="{x}" y1="{round(divider_y, 2)}" x2="{x + width}" y2="{round(divider_y, 2)}" '
                f'stroke="{stroke}" stroke-opacity="0.55" stroke-width="0.9"/>'
            )
    elif kind == "initial":
        initial_fill = str(node.get("fill", style_value(style, "text_primary")))
        lines.append(f'  <ellipse cx="{round(cx, 2)}" cy="{round(cy, 2)}" rx="{round(width / 2, 2)}" ry="{round(height / 2, 2)}" fill="{initial_fill}"/>')
    elif kind == "final":
        gap = max(2.2 if is_journal else 4.0, stroke_width * 2.0)
        inner_rx = max(1.0, width / 2 - gap)
        inner_ry = max(1.0, height / 2 - gap)
        final_fill = str(node.get("fill", style_value(style, "text_primary")))
        lines.extend(
            [
                f'  <ellipse cx="{round(cx, 2)}" cy="{round(cy, 2)}" rx="{round(width / 2, 2)}" ry="{round(height / 2, 2)}" fill="none" stroke="{stroke}" stroke-width="{stroke_width}"/>',
                f'  <ellipse cx="{round(cx, 2)}" cy="{round(cy, 2)}" rx="{round(inner_rx, 2)}" ry="{round(inner_ry, 2)}" fill="{final_fill}"/>',
            ]
        )
    elif kind == "trapezoid":
        tw_ratio = max(0.0, min(1.0, to_float(node.get("top_width_ratio", 0.5))))
        top_hw = (width * tw_ratio) / 2.0
        bot_hw = width / 2.0
        pts = (
            f"{round(cx - top_hw, 2)},{round(y, 2)} {round(cx + top_hw, 2)},{round(y, 2)} "
            f"{round(cx + bot_hw, 2)},{round(y + height, 2)} {round(cx - bot_hw, 2)},{round(y + height, 2)}"
        )
        lines.append(f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>')
        avg_w = (top_hw + bot_hw) - (10.0 if is_journal else 20.0)
        if label and avg_w >= 28.0:
            fitted, fs_ov, _ = _fit_node_title(label, avg_w, base_title_fs, min_fs=min_title_fs, allow_wrap=False)
            eff_fs = fs_ov or base_title_fs
            if _measure_text_px(fitted, eff_fs) <= avg_w + 4.0:
                ty_t = y + height * (0.64 if tw_ratio < 0.12 else 0.52) + eff_fs * 0.30
                lines.append(render_multiline_text(fitted, cx, ty_t, "middle", "node-title", round(eff_fs * 1.12, 2), font_size_override=fs_ov))
        return "\n".join(lines)
    elif kind == "polygon":
        rel_pts = node.get("points", [])
        abs_pts = " ".join(f"{round(x + to_float(p[0]) * width, 2)},{round(y + to_float(p[1]) * height, 2)}" for p in rel_pts)
        op_attr = f' fill-opacity="{to_float(node["fill_opacity"])}"' if "fill_opacity" in node else ""
        if abs_pts:
            lines.append(f'  <polygon points="{abs_pts}" fill="{fill}"{op_attr} stroke="{stroke}" stroke-width="{stroke_width}"/>')
        return "\n".join(lines)
    elif kind == "bar":
        rx_b = round(min(height / 2.0, 4.0 if is_journal else 7.0), 2)
        lines.append(f'  <rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx_b}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>')
        prog = max(0.0, min(100.0, to_float(node.get("progress", 0.0))))
        if prog > 0.0:
            pw_b = round(max(min(width, 6.0), width * (prog / 100.0)), 2)
            acc = str(node.get("accent_fill", stroke))
            lines.append(f'  <rect x="{x}" y="{y}" width="{pw_b}" height="{height}" rx="{rx_b}" fill="{acc}" fill-opacity="0.72"/>')
        if label:
            lines.append(render_multiline_text(label, x + width - (5.0 if is_journal else 10.0), cy + sub_fs * 0.34, "end", "node-sub", round(sub_fs * 1.12, 2)))
        return "\n".join(lines)
    elif kind == "label":
        if label:
            anchor = str(node.get("text_anchor", "middle")).lower()
            tx = x if anchor == "start" else (x + width if anchor == "end" else cx)
            cls_name = "section" if str(node.get("type_label", "")).upper() == "HEADER" else "node-sub"
            fs_lbl = to_float(style.get("_section_size" if cls_name == "section" else "_node_sub_size", sub_fs))
            lines.append(render_multiline_text(label, tx, cy + fs_lbl * 0.34, anchor, cls_name, round(fs_lbl * 1.12, 2)))
        return "\n".join(lines)

    if kind in {"diamond", "milestone"}:
        inner_w = max(24.0, width * 0.56)
    elif kind in {"ellipse", "use-case", "terminator", "circle"}:
        inner_w = max(28.0, width * 0.74)
    else:
        inner_w = max(28.0, width - (10.0 if is_journal else 20.0))

    if kind not in {"entity", "state", "initial", "final"} and label:
        if kind == "actor":
            actor_lines = _wrap_for_box(label, max(44.0, width * 1.15) if is_journal else max(80.0, width * 1.3), base_title_fs, max_lines=2)
            lines.append(render_multiline_text("\n".join(actor_lines), cx, y + height + (10 if is_journal else 18), "middle", "node-title", base_title_fs * 1.15))
        else:
            fitted, fs_ov, _ = _fit_node_title(label, inner_w, base_title_fs, min_fs=min_title_fs, allow_wrap=True)
            eff_fs = fs_ov or base_title_fs
            label_y = cy - (sub_fs * 0.45 if subtitle else 0.0) + eff_fs * 0.30
            lines.append(render_multiline_text(fitted, cx, label_y, "middle", "node-title", round(eff_fs * 1.12, 2), font_size_override=fs_ov))
    if kind not in {"entity", "state", "initial", "final"} and subtitle:
        sub_y = (y + height + (19 if is_journal else 36)) if kind == "actor" else (cy + base_title_fs * 0.75 + sub_fs * 0.5)
        wrapped_sub = "\n".join(_wrap_for_box(subtitle, inner_w, sub_fs, max_lines=2))
        lines.append(render_multiline_text(wrapped_sub, cx, sub_y, "middle", "node-sub", round(sub_fs * 1.12, 2)))
    if kind == "state":
        fitted, fs_ov, _ = _fit_node_title(label, inner_w, base_title_fs, min_fs=min_title_fs, allow_wrap=not bool(subtitle))
        eff_fs = fs_ov or base_title_fs
        title_y = y + ((12 if is_journal else 22) if subtitle else height / 2 + eff_fs * 0.30)
        lines.append(render_multiline_text(fitted, cx, title_y, "middle", "node-title", round(eff_fs * 1.12, 2), font_size_override=fs_ov))
        if subtitle:
            lines.append(render_multiline_text(subtitle, cx, y + height * 0.70, "middle", "node-sub", round(sub_fs * 1.12, 2)))
    if kind in {"initial", "final"} and label:
        lines.append(render_multiline_text(label, cx, y + height + (10 if is_journal else 18), "middle", "node-sub", round(sub_fs * 1.12, 2)))
    return "\n".join(lines)


def render_node(
    node: Dict[str, object],
    style: Dict[str, object],
    *,
    scope: str = "",
    profile_name: str = "standalone",
) -> str:
    is_journal = profile_name.startswith("journal")
    kind = str(node.get("kind", node.get("shape", "rect")))
    if kind == "data-store":
        cylinder_node = dict(node)
        cylinder_node["kind"] = "cylinder"
        return render_node(cylinder_node, style, scope=scope, profile_name=profile_name)
    if kind in {"process", "external-entity"}:
        return render_rect_node(node, style, kind, scope=scope, profile_name=profile_name)
    if kind in {
        "diamond", "circle", "ellipse", "actor", "entity", "state", "initial", "final",
        "terminator", "participant", "use-case", "timeline-event", "milestone",
        "trapezoid", "polygon", "bar", "label",
    }:
        return render_semantic_node(node, style, kind, profile_name=profile_name)
    if kind == "cylinder":
        x = to_float(node["x"])
        y = to_float(node["y"])
        width = to_float(node.get("width", 84 if is_journal else 160))
        height = to_float(node.get("height", 48 if is_journal else 110))
        rx = round(width / 2, 2)
        ry = round(min(7.5 if is_journal else 14.0, height / 6.5), 2)
        body_h = round(max(4.0, height - 2 * ry), 2)
        fill = str(node.get("fill", style_value(style, "node_fill")))
        stroke = str(node.get("stroke", style_value(style, "node_stroke")))
        stroke_width = to_float(node.get("stroke_width", 0.9 if is_journal else 1.8))
        label = str(node.get("label", ""))
        subtitle = str(node.get("sublabel", ""))
        cx = round(x + width / 2, 2)
        # Perimeter dasharray strokes ONLY the left and right vertical walls of <rect>,
        # eliminating horizontal seam lines while retaining fill+stroke attributes on <rect>.
        side_dash = f"0 {round(width, 2)} {body_h} {round(width, 2)} {body_h}"
        base_title_fs = to_float(style.get("_node_title_size", 9.3 if is_journal else 18.0))
        min_title_fs = 7.5 if is_journal else (14.0 if profile_name == "web-slide" else 13.5)
        sub_fs = to_float(style.get("_node_sub_size", 8.0 if is_journal else 12.0))
        fitted, fs_ov, _ = _fit_node_title(label, max(28.0, width - (12.0 if is_journal else 22.0)), base_title_fs, min_fs=min_title_fs, allow_wrap=True)
        eff_fs = fs_ov or base_title_fs
        body_center_y = y + ry * 1.45 + body_h / 2
        title_y = body_center_y - (sub_fs * 0.45 if subtitle else 0.0) + eff_fs * 0.28
        lines = [
            f'  <ellipse cx="{cx}" cy="{round(y + height - ry, 2)}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
            f'  <rect x="{x}" y="{round(y + ry, 2)}" width="{width}" height="{body_h}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}" stroke-dasharray="{side_dash}"/>',
            f'  <ellipse cx="{cx}" cy="{round(y + ry, 2)}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
            render_multiline_text(fitted, cx, title_y, "middle", "node-title", round(eff_fs * 1.12, 2), font_size_override=fs_ov),
        ]
        if subtitle:
            lines.append(render_multiline_text(subtitle, cx, title_y + eff_fs * 0.65 + sub_fs * 0.65, "middle", "node-sub", round(sub_fs * 1.12, 2)))
        return "\n".join(lines)
    return render_rect_node(node, style, kind, scope=scope, profile_name=profile_name)


def render_arrow(
    arrow: Dict[str, object],
    style: Dict[str, object],
    node_map: Dict[str, Node],
    route_obstacles: Sequence[Bounds],
    label_obstacles: Sequence[Bounds],
    *,
    slot_anchor: Optional[Tuple[Point, Optional[str], Point, Optional[str]]] = None,
    elbow_radius: float = 0.0,
    scope: str = "",
    canvas_width: Optional[float] = None,
    is_journal: bool = False,
) -> Tuple[str, str, Optional[Bounds], Bounds]:
    source_node = node_map.get(str(arrow.get("source"))) if arrow.get("source") else None
    target_node = node_map.get(str(arrow.get("target"))) if arrow.get("target") else None

    if slot_anchor is not None:
        start, eff_src_port, end, eff_tgt_port = slot_anchor
    else:
        start_hint = (to_float(arrow.get("x1")), to_float(arrow.get("y1")))
        end_hint = (to_float(arrow.get("x2")), to_float(arrow.get("y2")))
        eff_src_port = str(arrow.get("source_port", "")).strip().lower() or None
        eff_tgt_port = str(arrow.get("target_port", "")).strip().lower() or None
        start = anchor_point(source_node, end_hint if target_node is None else (target_node.cx, target_node.cy), eff_src_port) if source_node else start_hint
        end = anchor_point(target_node, start_hint if source_node is None else (source_node.cx, source_node.cy), eff_tgt_port) if target_node else end_hint

    # Exclude source/target outer boxes from padded obstacles, but keep their
    # 2px-inset interiors so routes can NEVER slice through their own endpoints!
    excluded_raw = set()
    endpoint_interiors: List[Bounds] = []
    for ep_node in (source_node, target_node):
        if ep_node is not None:
            vis_b = visual_node_bounds(ep_node.data, is_journal=is_journal)
            excluded_raw.add(ep_node.bounds)
            excluded_raw.add(vis_b)
            ep_ref = vis_b if ep_node.kind in {"document", "folder", "bot"} else ep_node.bounds
            inner = inset_bounds(ep_ref, 2.0)
            if inner is not None:
                endpoint_interiors.append(inner)
    obstacles = [bounds for bounds in route_obstacles if bounds not in excluded_raw]

    curve_mode = str(arrow.get("curve", "orthogonal")).strip().lower()
    if curve_mode == "bezier":
        mx = round((start[0] + end[0]) / 2.0, 2)
        path_d = f"M {round(start[0], 2)},{round(start[1], 2)} C {mx},{round(start[1], 2)} {mx},{round(end[1], 2)} {round(end[0], 2)},{round(end[1], 2)}"
        route = [start, (mx, start[1]), (mx, end[1]), end]
    elif curve_mode == "polyline":
        pts = [start, *[(to_float(p[0]), to_float(p[1])) for p in arrow.get("route_points", [])], end]
        path_d = "M " + " L ".join(f"{round(p[0], 2)},{round(p[1], 2)}" for p in pts)
        route = pts
    else:
        route = build_orthogonal_route(
            start,
            end,
            obstacles,
            endpoint_interiors,
            arrow,
            source_port=eff_src_port,
            target_port=eff_tgt_port,
            is_journal=is_journal,
        )
        path_d = format_orthogonal_path(route, radius=elbow_radius)
    color = color_for_flow(style, arrow)
    width = to_float(arrow.get("stroke_width", style_value(style, "arrow_width")))
    dash = arrow.get("stroke_dasharray")
    if dash is None and arrow.get("dashed"):
        dash = "4,2.5" if is_journal else "6,4"
    marker = marker_for_color(style, color, arrow, scope=scope)
    path = f'  <path d="{path_d}" fill="none" stroke="{color}" stroke-width="{width}"'
    ms_val = arrow.get("marker_start")
    if ms_val:
        if isinstance(ms_val, bool):
            path += f' marker-start="{marker}"'
        else:
            path += f' marker-start="url(#{_scoped_id(scope, str(ms_val))})"'
    if arrow.get("marker_end", True):
        path += f' marker-end="{marker}"'
    if dash:
        path += f' stroke-dasharray="{dash}"'
    if arrow.get("opacity") is not None:
        path += f' opacity="{arrow["opacity"]}"'
    path += "/>"
    label_svg = ""
    label_bounds = None

    label = str(arrow.get("label", "")).strip()
    if label:
        arr_fs = to_float(style.get("_arrow_label_size", 8.0 if is_journal else 12.0))
        all_lbl_obs = list(label_obstacles)
        clamp_w = canvas_width if is_journal else None
        label_x, label_y = choose_label_position_avoiding(
            route, label, all_lbl_obs, font_size=arr_fs, canvas_width=clamp_w, is_journal=is_journal
        )
        dx = to_float(arrow.get("label_dx", 0)) * (0.4 if is_journal else 1.0)
        dy = to_float(arrow.get("label_dy", -2 if is_journal else -4)) * (0.5 if is_journal else 1.0)
        cand_x, cand_y = label_x + dx, label_y + dy
        if clamp_w is not None:
            raw_b = estimate_label_bounds(cand_x, cand_y, label, arr_fs)
            half_lw = (raw_b[2] - raw_b[0]) / 2.0
            cand_x = min(max(cand_x, half_lw + 6.0), max(half_lw + 6.0, clamp_w - half_lw - 6.0))
        cand_box = estimate_label_bounds(cand_x, cand_y, label, arr_fs)
        if not any(bounds_intersect(cand_box, obs, 2.0) for obs in endpoint_interiors):
            label_x, label_y = cand_x, cand_y
        label_svg = render_label_badge(label_x, label_y, label, style, label_style=str(arrow.get("label_style", "badge")))
        label_bounds = estimate_label_bounds(label_x, label_y, label, arr_fs)
    route_padding = max(3.0 if is_journal else 4.0, width / 2 + ((6.0 if is_journal else 10.0) if arrow.get("marker_end", True) else 0.0))
    route_bounds = (
        min(point[0] for point in route) - route_padding,
        min(point[1] for point in route) - route_padding,
        max(point[0] for point in route) + route_padding,
        max(point[1] for point in route) + route_padding,
    )
    return path, label_svg, label_bounds, route_bounds


def render_legend(
    legend: Sequence[Dict[str, object]],
    style: Dict[str, object],
    width: float,
    height: float,
    data: Dict[str, object],
    *,
    arrows_data: Sequence[Dict[str, object]] = (),
    avoid_obstacles: Sequence[Bounds] = (),
    scope: str = "",
    is_journal: bool = False,
) -> str:
    layout = legend_layout(data, legend, width, height, style=style, avoid_obstacles=avoid_obstacles, is_journal=is_journal)
    if not layout:
        return ""
    legend_x, legend_y, box = layout
    leg_fs = to_float(style.get("_legend_size", 8.0 if is_journal else 12.0))
    row_step = 12.0 if is_journal else max(20.0, leg_fs * 1.65)
    line_len = 18.0 if is_journal else 30.0
    text_off = 24.0 if is_journal else 40.0
    lines = []
    for idx, item in enumerate(legend):
        y = round(legend_y + idx * row_step, 2)
        flow_key = FLOW_ALIASES.get(str(item.get("flow", "control")).lower(), "control")
        color = item.get("color") or style_value(style, "arrow_colors")[flow_key]
        marker = marker_for_color(style, str(color), {"flow": flow_key}, scope=scope)
        dash = item.get("stroke_dasharray")
        if dash is None:
            matching_arrows = [
                a for a in arrows_data
                if FLOW_ALIASES.get(str(a.get("flow", "control")).lower(), "control") == flow_key
            ]
            is_dashed = item.get("dashed") is True or (
                bool(matching_arrows)
                and all(bool(a.get("dashed") or a.get("stroke_dasharray")) for a in matching_arrows)
            )
            if is_dashed:
                dash = "4,2.5" if is_journal else "6,4"
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        lines.append(
            f'  <line x1="{round(legend_x, 2)}" y1="{y}" x2="{round(legend_x + line_len, 2)}" y2="{y}" '
            f'stroke="{color}" stroke-width="{style_value(style, "arrow_width")}"{dash_attr} marker-end="{marker}"/>'
        )
        lines.append(f'  <text x="{round(legend_x + text_off, 2)}" y="{round(y + leg_fs * 0.34, 2)}" class="legend">{_format_rich_inline(str(item.get("label", "")))}</text>')
    if data.get("legend_box"):
        bg = data.get("legend_box_fill", style_value(style, "arrow_label_bg"))
        opacity = data.get("legend_box_opacity", 0.92)
        rx = 4 if is_journal else 8
        lines.insert(
            0,
            f'  <rect x="{round(box[0], 2)}" y="{round(box[1], 2)}" width="{round(box[2] - box[0], 2)}" '
            f'height="{round(box[3] - box[1], 2)}" rx="{rx}" fill="{bg}" opacity="{opacity}"/>',
        )
    return "\n".join(lines)


def render_footer(data: Dict[str, object], style: Dict[str, object], width: float, height: float, *, is_journal: bool = False) -> str:
    layout = footer_layout(data, width, height, style=style, is_journal=is_journal)
    if not layout:
        return ""
    x, y, _ = layout
    text = str(data.get("footer", "")).strip()
    return f'  <text x="{round(x, 2)}" y="{round(y, 2)}" class="footnote">{_format_rich_inline(text)}</text>'


def build_svg(template_type: str, data: Dict[str, object]) -> str:
    data = prepare_diagram_data(template_type, data)
    profile_name = str(data.get("profile", "standalone")).strip().lower()
    is_journal = profile_name.startswith("journal")
    style_index, style = parse_style(data.get("style"))
    style = _apply_profile_style(profile_name, style)
    if data.get("style_overrides") and profile_name == "standalone":
        overrides = copy.deepcopy(data["style_overrides"])
        arrow_color_overrides = overrides.pop("arrow_colors", None)
        style.update(overrides)
        if arrow_color_overrides:
            style["arrow_colors"].update(arrow_color_overrides)

    if profile_name == "web-slide":
        _sanitize_for_web_slide(data)
    elif is_journal:
        _sanitize_for_journal(data, JOURNAL_CANVAS_PX[profile_name])

    use_scoped_ids = bool(data.get("scoped_ids")) or profile_name == "web-slide"
    scope = ""
    if use_scoped_ids:
        digest = hashlib.md5(json.dumps(data, sort_keys=True, default=str).encode("utf-8"), usedforsecurity=False).hexdigest()[:6]
        scope = f"tdr-{digest}"

    elbow_cfg = data.get("rounded_elbows")
    if isinstance(elbow_cfg, bool):
        elbow_radius = (8.0 if profile_name == "web-slide" else 4.0) if elbow_cfg else 0.0
    elif isinstance(elbow_cfg, (int, float)):
        elbow_radius = float(elbow_cfg)
    else:
        elbow_radius = to_float(style.get("_elbow_radius", 4.0))

    width, height = parse_template_viewbox(template_type, profile_name=profile_name)
    width = to_float(data.get("width", width))
    height = to_float(data.get("height", height))
    if data.get("viewBox"):
        match = re.match(r"0 0 ([0-9.]+) ([0-9.]+)", str(data["viewBox"]))
        if match:
            width = float(match.group(1))
            height = float(match.group(2))

    containers: List[Dict[str, object]] = data.get("containers", [])
    nodes_data: List[Dict[str, object]] = data.get("nodes", [])
    arrows_data: List[Dict[str, object]] = data.get("arrows", [])
    legend = data.get("legend", [])

    outer_pad = 14.0 if is_journal else 48.0
    if _should_show_header(data, profile_name) and not is_journal:
        width = max(
            width,
            _measure_text_px(data.get("title", "Diagram"), to_float(style_value(style, "title_size"))) + 96,
            _measure_text_px(data.get("subtitle", ""), to_float(style_value(style, "subtitle_size"))) + 96,
        )
    _, content_start_y = render_title_block(style, data, width, profile_name=profile_name)

    for node_data in nodes_data:
        if "y" not in node_data and node_data.get("auto_place"):
            node_data["y"] = content_start_y + to_float(node_data.get("offset_y", 0))

    content_bounds = explicit_content_bounds(data, is_journal=is_journal)
    if content_bounds:
        left, top, right, bottom = content_bounds
        dx = outer_pad - left if left < 4.0 else 0.0
        dy = max(content_start_y + (8.0 if is_journal else 20.0), outer_pad) - top if top < content_start_y else 0.0
        if dx or dy:
            translate_content(data, dx, dy)
            content_bounds = explicit_content_bounds(data, is_journal=is_journal)
        if content_bounds and not is_journal:
            width = max(width, content_bounds[2] + outer_pad)
            height = max(height, content_bounds[3] + outer_pad)
        elif content_bounds and is_journal:
            width = JOURNAL_CANVAS_PX[profile_name]
            height = max(height, content_bounds[3] + outer_pad)

    arrow_paths: List[str] = []
    arrow_labels: List[str] = []
    blueprint_block_svg = ""
    node_visual_obstacles: List[Bounds] = []

    for _ in range(4):
        normalized_nodes = [normalize_node(node, f"node-{idx}") for idx, node in enumerate(nodes_data)]
        node_map = {node.node_id: node for node in normalized_nodes}
        node_visual_obstacles = [visual_node_bounds(node, is_journal=is_journal) for node in nodes_data]
        container_rects = [
            rectangle_bounds(to_float(c["x"]), to_float(c["y"]), to_float(c["width"]), to_float(c["height"]))
            for c in containers
        ]
        section_obstacles = [
            bounds for container in containers
            if (bounds := container_header_bounds(container, node_visual_obstacles, is_journal=is_journal)) is not None
        ]
        for container in containers:
            side_res = _resolve_side_label_placement(container, node_visual_obstacles, is_journal=is_journal)
            if side_res is not None:
                section_obstacles.append(side_res[4])

        blueprint_block_svg, blueprint_block_bounds = (
            render_blueprint_title_block(data, style, style_index, width, height)
            if profile_name == "standalone"
            else ("", None)
        )
        legend_obstacles = list(node_visual_obstacles) + container_rects + ([blueprint_block_bounds] if blueprint_block_bounds else [])
        legend_reserved = legend_layout(
            data, legend, width, height, style=style, avoid_obstacles=legend_obstacles, is_journal=is_journal
        )
        footer_reserved = footer_layout(data, width, height, style=style, is_journal=is_journal)
        if footer_reserved and legend_reserved and bounds_intersect(footer_reserved[2], legend_reserved[2], 4.0):
            data["footer_y"] = legend_reserved[2][3] + (10.0 if is_journal else 18.0)
            footer_reserved = footer_layout(data, width, height, style=style, is_journal=is_journal)
        reserved_bounds = list(section_obstacles)
        for reserved in (legend_reserved, footer_reserved):
            if reserved:
                reserved_bounds.append(reserved[2])
        if blueprint_block_bounds:
            reserved_bounds.append(blueprint_block_bounds)

        slot_anchors = compute_port_slots(arrows_data, node_map, is_journal=is_journal)
        arrow_paths = []
        arrow_labels = []
        route_and_label_bounds: List[Bounds] = []
        route_obstacle_nodes = [
            visual_node_bounds(node, is_journal=is_journal)
            for node in nodes_data
            if str(node.get("kind", node.get("shape", "rect"))) not in {"polygon", "label"}
        ]
        route_obstacles = route_obstacle_nodes + reserved_bounds
        label_obstacles = list(node_visual_obstacles) + reserved_bounds
        for arrow_idx, arrow in enumerate(arrows_data):
            path_svg, label_svg, label_bounds, route_bounds = render_arrow(
                arrow,
                style,
                node_map,
                route_obstacles,
                label_obstacles,
                slot_anchor=slot_anchors[arrow_idx],
                elbow_radius=elbow_radius,
                scope=scope,
                canvas_width=width,
                is_journal=is_journal,
            )
            arrow_paths.append(path_svg)
            route_and_label_bounds.append(route_bounds)
            if label_svg:
                arrow_labels.append(label_svg)
            if label_bounds:
                label_obstacles.append(label_bounds)
                route_and_label_bounds.append(label_bounds)

        all_visible: List[Bounds] = list(node_visual_obstacles) + container_rects + route_and_label_bounds + reserved_bounds
        visible = union_bounds(all_visible)
        if not visible:
            break
        min_x, min_y, max_x, max_y = visible
        if min_x < 2.0 or min_y < 2.0:
            dx = outer_pad - min_x if min_x < 2.0 else 0.0
            dy = max(content_start_y + (6.0 if is_journal else 18.0), outer_pad) - min_y if min_y < 2.0 else 0.0
            translate_content(data, dx, dy)
            continue
        expanded_width = JOURNAL_CANVAS_PX[profile_name] if is_journal else max(width, max_x + outer_pad)
        if is_journal and max_x > expanded_width - 3.0:
            # Shift left if left margin allows, otherwise proportionally compress x
            avail_shift = max(0.0, min_x - 8.0)
            needed = max_x - (expanded_width - 8.0)
            if avail_shift >= needed:
                translate_content(data, -needed, 0.0)
            else:
                _sanitize_for_journal(data, JOURNAL_CANVAS_PX[profile_name] - 12.0)
            continue
        expanded_height = max(height, max_y + (16.0 if is_journal else 38.0))
        if expanded_width > width + 0.5 or expanded_height > height + 0.5:
            width, height = expanded_width, expanded_height
            continue
        break

    # In web-slide profile, guarantee screen-equivalent font size >= 15px on 1920x1080 stage
    if profile_name == "web-slide" and width > 1120.0:
        min_stage_fs = math.ceil(15.2 * width / 1600.0)
        if min_stage_fs > 14:
            for fs_key in ("_node_sub_size", "_arrow_label_size", "_legend_size", "_section_size", "_footnote_size", "type_label_size"):
                style[fs_key] = max(int(style.get(fs_key, 14)), min_stage_fs)
            style["_node_title_size"] = max(int(style.get("_node_title_size", 18)), min_stage_fs + 3)

    width = float(math.ceil(width))
    height = float(math.ceil(height))
    defs = render_defs(style_index, style, scope=scope, profile_name=profile_name)
    canvas = render_canvas(style_index, style, width, height, scope=scope, profile_name=profile_name)
    title_block, _ = render_title_block(style, data, width, profile_name=profile_name)
    window_controls = render_window_controls(data, style_index, width) if profile_name == "standalone" else ""
    header_meta = render_header_meta(data, style, width) if profile_name != "journal-single" else ""
    diagram_title = str(data.get("title") or "Diagram")
    diagram_desc = str(
        data.get("description")
        or data.get("subtitle")
        or f"Technical diagram: {diagram_title}"
    )
    title_id = _scoped_id(scope, "diagram-title")
    desc_id = _scoped_id(scope, "diagram-desc")
    svg_id_attr = f' id="{scope}"' if scope else ""
    profile_attrs = f' data-profile="{profile_name}"' if profile_name != "standalone" else ""
    if profile_name == "web-slide":
        profile_attrs += ' data-color-mode="css-vars"'
    if is_journal:
        phys_w_mm = JOURNAL_PHYSICAL_MM[profile_name]
        phys_h_mm = round(height * phys_w_mm / width, 2)
        size_attrs = f'width="{phys_w_mm:g}mm" height="{phys_h_mm:.2f}mm"'
    else:
        size_attrs = f'width="{int(width)}" height="{int(height)}"'

    lines = [
        f'<svg{svg_id_attr} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {int(width)} {int(height)}" '
        f'{size_attrs} role="img" aria-labelledby="{title_id} {desc_id}"{profile_attrs}>',
        f'  <title id="{title_id}">{normalize_text(diagram_title)}</title>',
        f'  <desc id="{desc_id}">{normalize_text(diagram_desc)}</desc>',
        defs,
        canvas,
    ]
    if window_controls:
        lines.append(window_controls)
    if header_meta:
        lines.append(header_meta)
    if title_block:
        lines.append(title_block)
    for container in containers:
        lines.append(render_section(container, style, node_visual_obstacles, is_journal=is_journal))

    lines.extend(path for path in arrow_paths if path)

    for node_data in nodes_data:
        lines.append(render_node(node_data, style, scope=scope, profile_name=profile_name))

    lines.extend(label for label in arrow_labels if label)

    legend_obs = list(node_visual_obstacles) + container_rects + ([blueprint_block_bounds] if blueprint_block_bounds else [])
    legend_svg = render_legend(
        legend,
        style,
        width,
        height,
        data,
        arrows_data=arrows_data,
        avoid_obstacles=legend_obs,
        scope=scope,
        is_journal=is_journal,
    )
    if legend_svg:
        lines.append(legend_svg)

    if blueprint_block_svg:
        lines.append(blueprint_block_svg)

    footer_svg = render_footer(data, style, width, height, is_journal=is_journal)
    if footer_svg:
        lines.append(footer_svg)

    lines.append("</svg>")
    return "\n".join(line for line in lines if line)


def atomic_write_svg(output_path: str, svg_content: str) -> None:
    """Validate XML then atomically replace the destination in its directory."""
    try:
        ET.fromstring(svg_content)
    except ET.ParseError as exc:
        raise ValueError(f"Generated SVG is not valid XML: {exc}") from exc
    absolute_path = os.path.abspath(output_path)
    output_dir = os.path.dirname(absolute_path)
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(f"Output directory does not exist: {output_dir}")
    old_mode: Optional[int] = None
    if os.path.exists(absolute_path):
        old_mode = os.stat(absolute_path).st_mode & 0o777
    descriptor, temporary_path = tempfile.mkstemp(
        prefix=f".{os.path.basename(absolute_path)}.", suffix=".tmp", dir=output_dir
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(svg_content)
            handle.flush()
            os.fsync(handle.fileno())
        if old_mode is not None:
            os.chmod(temporary_path, old_mode)
        os.replace(temporary_path, absolute_path)
        try:
            directory_fd = os.open(output_dir, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            # Directory fsync is not available on every supported platform;
            # the file replacement itself has already completed atomically.
            pass
    except Exception:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python3 generate-from-template.py <template-type> <output-path> [data-json]")
        sys.exit(1)

    template_type = sys.argv[1]
    output_path = sys.argv[2]

    try:
        if len(sys.argv) > 3:
            raw_arg = sys.argv[3]
            if raw_arg.endswith('.json') and os.path.exists(raw_arg):
                with open(raw_arg, "r", encoding="utf-8") as f:
                    data = json.load(f)
            else:
                data = json.loads(raw_arg)
        else:
            data = json.load(sys.stdin)
        svg_content = build_svg(template_type, data)
        atomic_write_svg(output_path, svg_content)
        print(f"✓ SVG generated: {output_path}")
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    except json.JSONDecodeError as exc:
        print(f"Error: Invalid JSON: {exc}")
        sys.exit(1)
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    except Exception as exc:  # pragma: no cover
        print(f"Unexpected error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
