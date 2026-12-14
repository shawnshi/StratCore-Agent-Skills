#!/usr/bin/env python3
"""Normalize diagram-specific input into the renderer's common model.

``prepare_diagram`` is intentionally free of SVG concerns.  It validates the
semantic model, assigns a deterministic starter layout where one is needed,
and returns ordinary ``nodes`` and ``arrows``.  The input mapping is never
modified.
"""

from __future__ import annotations

import copy
import math
import re
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Dict, Iterable, List, MutableMapping, Optional, Tuple


SUPPORTED_DIAGRAM_TYPES = frozenset(
    {
        "architecture",
        "data-flow",
        "flowchart",
        "sequence",
        "state-machine",
        "er-diagram",
        "use-case",
        "timeline",
        "deployment-topology",
        "swimlane",
        "quadrant",
        "pyramid",
        "radar",
        "mind-map",
        "sankey",
        "gantt",
        "burndown",
    }
)


_TYPE_ALIASES = {
    "architecture": "architecture",
    "system-architecture": "architecture",
    "agent-architecture": "architecture",
    "agent": "architecture",
    "memory": "architecture",
    "network-topology": "architecture",
    "comparison": "architecture",
    "comparison-matrix": "architecture",
    "data-flow": "data-flow",
    "dataflow": "data-flow",
    "dfd": "data-flow",
    "flowchart": "flowchart",
    "flow-chart": "flowchart",
    "process-flow": "flowchart",
    "sequence": "sequence",
    "sequence-diagram": "sequence",
    "state-machine": "state-machine",
    "statechart": "state-machine",
    "state-diagram": "state-machine",
    "er": "er-diagram",
    "erd": "er-diagram",
    "er-diagram": "er-diagram",
    "entity-relationship": "er-diagram",
    "use-case": "use-case",
    "usecase": "use-case",
    "use-case-diagram": "use-case",
    "timeline": "timeline",
    "roadmap": "timeline",
    "deployment-topology": "deployment-topology",
    "deployment": "deployment-topology",
    "integration-topology": "deployment-topology",
    "topology": "deployment-topology",
    "swimlane": "swimlane",
    "swimlane-flowchart": "swimlane",
    "bpmn": "swimlane",
    "cross-functional": "swimlane",
    "quadrant": "quadrant",
    "matrix": "quadrant",
    "2x2": "quadrant",
    "2x2-matrix": "quadrant",
    "quadrant-matrix": "quadrant",
    "pyramid": "pyramid",
    "pyramid-hierarchy": "pyramid",
    "hierarchy-pyramid": "pyramid",
    "radar": "radar",
    "radar-chart": "radar",
    "spider": "radar",
    "spider-chart": "radar",
    "mind-map": "mind-map",
    "mindmap": "mind-map",
    "radial-map": "mind-map",
    "sankey": "sankey",
    "sankey-diagram": "sankey",
    "sankey-flow": "sankey",
    "gantt": "gantt",
    "gantt-chart": "gantt",
    "gantt-schedule": "gantt",
    "burndown": "burndown",
    "burndown-chart": "burndown",
    "sprint-burndown": "burndown",
}


def _safe_id(prefix: str, raw: object, index: int, used: Optional[set] = None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.:-]", "-", str(raw or "")).strip("-")
    base = f"{prefix}_{cleaned}" if cleaned else f"{prefix}_{index + 1}"
    base = base[:120]
    if used is None:
        return base
    cand = base
    n = 2
    while cand in used:
        cand = f"{base[:112]}_{n}"
        n += 1
    used.add(cand)
    return cand


_VALID_FLOWS = frozenset({"control", "write", "read", "data", "async", "feedback", "neutral"})


def _fail(path: str, message: str) -> None:
    raise ValueError(f"{path}: {message}")


def _canonical_type(value: object, path: str = "template_type") -> str:
    if not isinstance(value, str) or not value.strip():
        _fail(path, "must be a non-empty string")
    token = re.sub(r"[\s_]+", "-", value.strip().lower())
    canonical = _TYPE_ALIASES.get(token)
    if canonical is None:
        supported = ", ".join(sorted(SUPPORTED_DIAGRAM_TYPES))
        _fail(path, f"unsupported diagram type {value!r}; expected one of {supported}")
    return canonical


def _list(value: object, path: str, *, required: bool = False) -> List[object]:
    if value is None:
        if required:
            _fail(path, "is required")
        return []
    if not isinstance(value, list):
        _fail(path, "must be an array")
    if required and not value:
        _fail(path, "must contain at least one item")
    return value


def _mapping(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        _fail(path, "must be an object")
    return value


def _string(value: object, path: str, *, required: bool = True) -> str:
    if value is None:
        if required:
            _fail(path, "is required")
        return ""
    if not isinstance(value, str):
        _fail(path, "must be a string")
    result = value.strip()
    if required and not result:
        _fail(path, "must be a non-empty string")
    return result


def _number(value: object, path: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(path, "must be a number")
    result = float(value)
    if not math.isfinite(result):
        _fail(path, "must be finite")
    if positive and result <= 0:
        _fail(path, "must be greater than zero")
    return result


def _item_id(item: Mapping[str, object], path: str) -> str:
    return _string(item.get("id"), f"{path}.id")


def _label(
    item: Mapping[str, object],
    path: str,
    *,
    default: Optional[str] = None,
    required: bool = True,
) -> str:
    raw = item.get("label", item.get("name", item.get("title")))
    if raw is None and default is not None:
        return default
    return _string(raw, f"{path}.label", required=required)


def _check_unique(identifier: str, path: str, seen: MutableMapping[str, str]) -> None:
    if identifier in seen:
        _fail(path, f"duplicate id {identifier!r}; first declared at {seen[identifier]}")
    seen[identifier] = path


def _relation_ends(
    item: Mapping[str, object], path: str, known_ids: Iterable[str]
) -> Tuple[str, str]:
    source = _string(item.get("from", item.get("source")), f"{path}.from")
    target = _string(item.get("to", item.get("target")), f"{path}.to")
    known = set(known_ids)
    if source not in known:
        _fail(f"{path}.from", f"references unknown id {source!r}")
    if target not in known:
        _fail(f"{path}.to", f"references unknown id {target!r}")
    return source, target


def _base(data: Mapping[str, object], consumed: Sequence[str]) -> Dict[str, object]:
    result = copy.deepcopy(dict(data))
    for key in consumed:
        result.pop(key, None)
    return result


def _est_width(text: object, font_size: float = 18.0) -> float:
    total = 0.0
    for ch in str(text or "").replace("\\n", "\n").splitlines()[0] if str(text or "") else "":
        if ord(ch) > 0x2E80:
            total += font_size * 1.0
        elif ch.isupper():
            total += font_size * 0.66
        elif ch.isspace():
            total += font_size * 0.34
        else:
            total += font_size * 0.58
    lines = str(text or "").replace("\\n", "\n").splitlines() or [""]
    if len(lines) <= 1:
        return total
    return max(_est_width(line, font_size) for line in lines)


def _node_size(node: Mapping[str, object]) -> Tuple[float, float]:
    width = node.get("width", 180)
    height = node.get("height", 72)
    return float(width), float(height)


def _layered_layout(
    nodes: List[Dict[str, object]],
    edges: Sequence[Tuple[str, str]],
    *,
    canvas_width: float,
    start_y: float = 126,
    horizontal_gap: float = 64,
    vertical_gap: float = 84,
) -> Tuple[float, float]:
    """Fill missing x/y values while retaining all explicit coordinates."""

    if not nodes:
        return canvas_width, start_y

    order = [str(node["id"]) for node in nodes]
    positions = {identifier: index for index, identifier in enumerate(order)}
    incoming = {identifier: 0 for identifier in order}
    outgoing = {identifier: [] for identifier in order}
    for source, target in edges:
        if source in outgoing and target in incoming and source != target:
            outgoing[source].append(target)
            incoming[target] += 1

    rank = {identifier: 0 for identifier in order}
    queue = deque(identifier for identifier in order if incoming[identifier] == 0)
    processed = set()
    while queue:
        identifier = queue.popleft()
        processed.add(identifier)
        for target in outgoing[identifier]:
            rank[target] = max(rank[target], rank[identifier] + 1)
            incoming[target] -= 1
            if incoming[target] == 0:
                queue.append(target)

    # Cycles are valid in flows and state machines.  Keep unresolved nodes in
    # deterministic input order instead of repeatedly relaxing the cycle.
    unresolved = [identifier for identifier in order if identifier not in processed]
    if unresolved:
        cycle_rank = max(rank.values(), default=-1) + 1
        for identifier in unresolved:
            rank[identifier] = cycle_rank

    layers: Dict[int, List[Dict[str, object]]] = {}
    for node in sorted(nodes, key=lambda item: positions[str(item["id"])]):
        layers.setdefault(rank[str(node["id"])], []).append(node)

    maximum_right = canvas_width
    maximum_bottom = start_y
    current_y = start_y
    for layer_index in sorted(layers):
        layer = layers[layer_index]
        widths = [_node_size(node)[0] for node in layer]
        heights = [_node_size(node)[1] for node in layer]
        total_width = sum(widths) + horizontal_gap * max(0, len(layer) - 1)
        required_width = total_width + 80
        if any("x" not in node or "y" not in node for node in layer):
            canvas_width = max(canvas_width, required_width)
        cursor_x = max(40.0, (canvas_width - total_width) / 2)
        layer_height = max(heights, default=72)
        for node, width, height in zip(layer, widths, heights):
            if "x" not in node:
                node["x"] = round(cursor_x, 2)
            if "y" not in node:
                node["y"] = round(current_y + (layer_height - height) / 2, 2)
            cursor_x += width + horizontal_gap
            maximum_right = max(maximum_right, float(node["x"]) + width + 40)
            maximum_bottom = max(maximum_bottom, float(node["y"]) + height + 40)
        current_y += layer_height + vertical_gap
    return max(canvas_width, maximum_right), maximum_bottom


def _grid_layout(
    nodes: List[Dict[str, object]],
    *,
    canvas_width: float,
    start_y: float = 126,
    columns: Optional[int] = None,
) -> Tuple[float, float]:
    if not nodes:
        return canvas_width, start_y
    columns = columns or max(1, min(4, math.ceil(math.sqrt(len(nodes)))))
    cell_width = max(210.0, (canvas_width - 80) / columns)
    row_height = max((_node_size(node)[1] for node in nodes), default=72) + 76
    for index, node in enumerate(nodes):
        width, height = _node_size(node)
        row, column = divmod(index, columns)
        if "x" not in node:
            node["x"] = round(40 + column * cell_width + (cell_width - width) / 2, 2)
        if "y" not in node:
            node["y"] = round(start_y + row * row_height, 2)
    rows = math.ceil(len(nodes) / columns)
    return max(canvas_width, 80 + columns * cell_width), start_y + rows * row_height + 20


def _set_ports(arrow: Dict[str, object], nodes: Mapping[str, Mapping[str, object]]) -> None:
    source = nodes.get(str(arrow.get("source", "")))
    target = nodes.get(str(arrow.get("target", "")))
    if source is None or target is None or source is target:
        return
    sw, sh = _node_size(source)
    tw, th = _node_size(target)
    sx = float(source.get("x", 0)) + sw / 2
    sy = float(source.get("y", 0)) + sh / 2
    tx = float(target.get("x", 0)) + tw / 2
    ty = float(target.get("y", 0)) + th / 2
    if abs(ty - sy) >= abs(tx - sx):
        arrow.setdefault("source_port", "bottom" if ty >= sy else "top")
        arrow.setdefault("target_port", "top" if ty >= sy else "bottom")
    else:
        arrow.setdefault("source_port", "right" if tx >= sx else "left")
        arrow.setdefault("target_port", "left" if tx >= sx else "right")


def _validate_common(result: Dict[str, object]) -> None:
    nodes = _list(result.get("nodes", []), "nodes")
    arrows = _list(result.get("arrows", []), "arrows")
    known: Dict[str, str] = {}
    for index, raw_node in enumerate(nodes):
        path = f"nodes[{index}]"
        node = _mapping(raw_node, path)
        identifier = _item_id(node, path)
        _check_unique(identifier, f"{path}.id", known)
        for key in ("x", "y"):
            if key in node:
                _number(node[key], f"{path}.{key}")
        for key in ("width", "height"):
            if key in node:
                _number(node[key], f"{path}.{key}", positive=True)

    ids = set(known)
    for index, raw_arrow in enumerate(arrows):
        path = f"arrows[{index}]"
        arrow = _mapping(raw_arrow, path)
        source = arrow.get("source")
        target = arrow.get("target")
        if source is not None:
            source_id = _string(source, f"{path}.source")
            if source_id not in ids:
                _fail(f"{path}.source", f"references unknown node {source_id!r}")
        if target is not None:
            target_id = _string(target, f"{path}.target")
            if target_id not in ids:
                _fail(f"{path}.target", f"references unknown node {target_id!r}")
        if source is None:
            for key in ("x1", "y1"):
                if key not in arrow:
                    _fail(f"{path}.{key}", "is required when source is omitted")
                _number(arrow[key], f"{path}.{key}")
        if target is None:
            for key in ("x2", "y2"):
                if key not in arrow:
                    _fail(f"{path}.{key}", "is required when target is omitted")
                _number(arrow[key], f"{path}.{key}")


def _prepare_generic(data: Mapping[str, object]) -> Dict[str, object]:
    result = _base(data, ())
    nodes = _list(result.get("nodes", []), "nodes")
    arrows = _list(result.get("arrows", []), "arrows")
    # Validate identifiers and references before layout so malformed input
    # reports a field path rather than leaking a KeyError from the layout code.
    _validate_common(result)
    mutable_nodes = [dict(node) if isinstance(node, Mapping) else node for node in nodes]
    result["nodes"] = mutable_nodes
    edge_pairs = []
    for arrow in arrows:
        if isinstance(arrow, Mapping) and arrow.get("source") and arrow.get("target"):
            edge_pairs.append((str(arrow["source"]), str(arrow["target"])))
    width = float(result.get("width", 960))
    width, required_height = _layered_layout(
        mutable_nodes, edge_pairs, canvas_width=width
    )
    if mutable_nodes:
        result["width"] = max(float(result.get("width", 0)), width)
        result["height"] = max(float(result.get("height", 0)), required_height)
    node_map = {str(node["id"]): node for node in mutable_nodes if isinstance(node, Mapping) and "id" in node}
    result["arrows"] = [dict(arrow) if isinstance(arrow, Mapping) else arrow for arrow in arrows]
    for arrow in result["arrows"]:
        if isinstance(arrow, dict):
            _set_ports(arrow, node_map)
    return result


def _prepare_architecture(data: Mapping[str, object]) -> Dict[str, object]:
    if "components" not in data and "connections" not in data and "relationships" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with architecture components/connections")
    components = _list(data.get("components"), "components", required=True)
    links = _list(
        data.get("connections", data.get("relationships", [])), "connections"
    )
    result = _base(data, ("components", "connections", "relationships"))
    seen: Dict[str, str] = {}
    nodes: List[Dict[str, object]] = []
    for index, raw in enumerate(components):
        path = f"components[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        node = copy.deepcopy(dict(item))
        node["id"] = identifier
        node["label"] = _label(item, path)
        node.setdefault("kind", "rect")
        node.setdefault("semantic_type", "component")
        if item.get("type") and not item.get("type_label"):
            node["type_label"] = _string(item["type"], f"{path}.type", required=False).upper()
        nodes.append(node)
    arrows: List[Dict[str, object]] = []
    for index, raw in enumerate(links):
        path = f"connections[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        arrow = copy.deepcopy(dict(item))
        arrow.pop("from", None)
        arrow.pop("to", None)
        arrow["source"] = source
        arrow["target"] = target
        arrow.setdefault("flow", "control")
        arrow.setdefault("semantic_type", "connection")
        arrows.append(arrow)
    result["nodes"] = nodes
    result["arrows"] = arrows
    return _prepare_generic(result)


def _prepare_data_flow(data: Mapping[str, object]) -> Dict[str, object]:
    semantic_keys = {
        "external_entities",
        "externalEntities",
        "processes",
        "data_stores",
        "dataStores",
    }
    if not semantic_keys.intersection(data):
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with data-flow semantic collections")
    entity_key = "external_entities" if "external_entities" in data else "externalEntities"
    store_key = "data_stores" if "data_stores" in data else "dataStores"
    groups = [
        (entity_key, _list(data.get(entity_key, []), entity_key), "external-entity", "rect"),
        ("processes", _list(data.get("processes", []), "processes"), "process", "process"),
        (store_key, _list(data.get(store_key, []), store_key), "data-store", "data-store"),
    ]
    if not any(items for _, items, _, _ in groups):
        _fail("processes", "data-flow requires at least one entity, process, or data store")
    result = _base(
        data,
        ("external_entities", "externalEntities", "processes", "data_stores", "dataStores", "flows"),
    )
    seen: Dict[str, str] = {}
    nodes: List[Dict[str, object]] = []
    for key, items, semantic_type, kind in groups:
        for index, raw in enumerate(items):
            path = f"{key}[{index}]"
            item = _mapping(raw, path)
            identifier = _item_id(item, path)
            _check_unique(identifier, f"{path}.id", seen)
            node = copy.deepcopy(dict(item))
            node["id"] = identifier
            node["label"] = _label(item, path)
            node.setdefault("kind", kind)
            node["semantic_type"] = semantic_type
            node.setdefault("type_label", semantic_type.replace("-", " ").upper())
            nodes.append(node)
    arrows: List[Dict[str, object]] = []
    for index, raw in enumerate(_list(data.get("flows", []), "flows")):
        path = f"flows[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        arrow = copy.deepcopy(dict(item))
        arrow.pop("from", None)
        arrow.pop("to", None)
        arrow["source"] = source
        arrow["target"] = target
        arrow["label"] = _string(item.get("label"), f"{path}.label")
        arrow.setdefault("flow", "data")
        arrow["semantic_type"] = "data-flow"
        arrows.append(arrow)
    result["nodes"] = nodes
    result["arrows"] = arrows
    return _prepare_generic(result)


_FLOW_STEP_ALIASES = {
    "start": "start",
    "initial": "start",
    "start-event": "start",
    "end": "end",
    "stop": "end",
    "final": "end",
    "end-event": "end",
    "process": "process",
    "action": "process",
    "task": "process",
    "decision": "decision",
    "condition": "decision",
    "gateway": "decision",
    "exclusion": "exclusion",
    "exclude": "exclusion",
    "side-note": "exclusion",
}


def _prepare_flowchart(data: Mapping[str, object]) -> Dict[str, object]:
    if "lanes" in data:
        return _prepare_swimlane(data)
    if "steps" not in data and "flows" not in data:
        return _prepare_generic(data)
    step_key = "steps" if "steps" in data else "nodes"
    flow_key = "flows" if "flows" in data else "arrows"
    steps = _list(data.get(step_key), step_key, required=True)
    flows = _list(data.get(flow_key, []), flow_key)
    result = _base(data, ("steps", "flows", "nodes", "arrows"))
    seen: Dict[str, str] = {}
    nodes: List[Dict[str, object]] = []
    step_types: Dict[str, str] = {}
    for index, raw in enumerate(steps):
        path = f"{step_key}[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        declared = item.get("type", item.get("node_type"))
        if declared is None and str(item.get("kind", "")).lower() in _FLOW_STEP_ALIASES:
            declared = item.get("kind")
        token = str(declared or "process").strip().lower().replace("_", "-")
        step_type = _FLOW_STEP_ALIASES.get(token)
        if step_type is None:
            _fail(f"{path}.type", "must be start, end, process, decision, or exclusion")
        default_label = "Start" if step_type == "start" else "End" if step_type == "end" else None
        node = copy.deepcopy(dict(item))
        for key in ("type", "node_type"):
            node.pop(key, None)
        node["id"] = identifier
        node["label"] = _label(item, path, default=default_label)
        node["semantic_type"] = step_type
        node["type_label"] = step_type.upper()
        est_w = _est_width(node["label"], 18.0)
        if step_type in {"start", "end"}:
            node["kind"] = "terminator"
            node.setdefault("width", max(132, min(240, round(est_w / 0.74 + 36))))
            node.setdefault("height", 48)
        elif step_type == "decision":
            node["kind"] = "diamond"
            node.setdefault("width", max(176, min(280, round(est_w / 0.62 + 42))))
            node.setdefault("height", 108)
        elif step_type == "exclusion":
            node["kind"] = "rect"
            node.setdefault("width", max(186, min(280, round(est_w + 42))))
            node.setdefault("height", 68)
        else:
            node["kind"] = "process"
            node.setdefault("width", max(180, min(280, round(est_w + 44))))
            node.setdefault("height", 66)
        nodes.append(node)
        step_types[identifier] = step_type

    if "start" not in step_types.values():
        _fail(step_key, "must contain at least one start step")
    if "end" not in step_types.values():
        _fail(step_key, "must contain at least one end step")

    arrows: List[Dict[str, object]] = []
    outgoing: Dict[str, int] = {identifier: 0 for identifier in seen}
    exclusion_sources: Dict[str, str] = {}
    for index, raw in enumerate(flows):
        path = f"{flow_key}[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        outgoing[source] += 1
        arrow = copy.deepcopy(dict(item))
        arrow.pop("from", None)
        arrow.pop("to", None)
        arrow["source"] = source
        arrow["target"] = target
        arrow.setdefault("flow", "neutral" if step_types.get(target) == "exclusion" else "control")
        if step_types.get(target) == "exclusion":
            arrow.setdefault("source_port", "right")
            arrow.setdefault("target_port", "left")
            exclusion_sources.setdefault(target, source)
        arrow["semantic_type"] = "flow"
        arrows.append(arrow)
    for identifier, count in outgoing.items():
        if step_types[identifier] == "decision" and count < 2:
            _fail(
                f"{step_key}[{list(seen).index(identifier)}]",
                "decision must have at least two outgoing flows",
            )
    trunk_nodes = [node for node in nodes if step_types.get(str(node["id"])) != "exclusion"]
    exclusion_nodes = [node for node in nodes if step_types.get(str(node["id"])) == "exclusion"]
    if exclusion_nodes:
        trunk_edges = [
            (str(a["source"]), str(a["target"]))
            for a in arrows
            if step_types.get(str(a["target"])) != "exclusion"
            and step_types.get(str(a["source"])) != "exclusion"
        ]
        base_width = float(result.get("width", 960))
        trunk_canvas = max(320.0, min(base_width * 0.46, 440.0))
        laid_width, laid_height = _layered_layout(trunk_nodes, trunk_edges, canvas_width=trunk_canvas)
        trunk_map = {str(n["id"]): n for n in trunk_nodes}
        max_trunk_right = max(
            (float(n["x"]) + _node_size(n)[0] for n in trunk_nodes),
            default=trunk_canvas / 2,
        )
        side_x = round(max_trunk_right + 136, 2)
        occupied_y: List[Tuple[float, float]] = []
        for ex_node in exclusion_nodes:
            ex_id = str(ex_node["id"])
            src_node = trunk_map.get(exclusion_sources.get(ex_id, ""))
            ex_w, ex_h = _node_size(ex_node)
            pref_y = float(src_node["y"]) + (_node_size(src_node)[1] - ex_h) / 2 if src_node else 140.0
            while any(not (pref_y + ex_h + 18 <= top or bot + 18 <= pref_y) for top, bot in occupied_y):
                pref_y += ex_h + 22
            ex_node.setdefault("x", side_x)
            ex_node.setdefault("y", round(pref_y, 2))
            occupied_y.append((float(ex_node["y"]), float(ex_node["y"]) + ex_h))
            laid_width = max(laid_width, float(ex_node["x"]) + ex_w + 56)
            laid_height = max(laid_height, float(ex_node["y"]) + ex_h + 48)
        result["width"] = max(float(result.get("width", 0)), laid_width)
        result["height"] = max(float(result.get("height", 0)), laid_height)
    result["nodes"] = nodes
    result["arrows"] = arrows
    return _prepare_generic(result)


_MESSAGE_TYPES = {
    "sync": "sync",
    "synchronous": "sync",
    "call": "sync",
    "async": "async",
    "asynchronous": "async",
    "signal": "async",
    "return": "return",
    "reply": "return",
    "response": "return",
}


def _prepare_sequence(data: Mapping[str, object]) -> Dict[str, object]:
    if "participants" not in data and "messages" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with sequence participants/messages")
    participants = _list(data.get("participants"), "participants", required=True)
    messages = _list(data.get("messages", []), "messages")
    fragments_raw = _list(data.get("fragments", []), "fragments")
    lifeline_spec = data.get("lifelines", None)
    result = _base(data, ("participants", "messages", "lifelines", "fragments"))
    seen: Dict[str, str] = {}
    normalized_participants: List[Tuple[str, Mapping[str, object], str]] = []
    for index, raw in enumerate(participants):
        path = f"participants[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        normalized_participants.append((identifier, item, _label(item, path)))

    width = max(float(result.get("width", 960)), 220 + len(participants) * 180)
    head_y = 116.0
    head_width = min(164.0, max(112.0, (width - 100) / len(participants) - 38))
    head_height = 58.0
    edge_margin = head_width / 2 + 40
    centers = {
        identifier: edge_margin
        + index * ((width - 2 * edge_margin) / max(1, len(participants) - 1))
        for index, (identifier, _, _) in enumerate(normalized_participants)
    }
    if len(participants) == 1:
        centers[normalized_participants[0][0]] = width / 2

    nodes: List[Dict[str, object]] = []
    for identifier, item, label in normalized_participants:
        node = copy.deepcopy(dict(item))
        node["id"] = identifier
        node["label"] = label
        node["kind"] = "participant"
        node["semantic_type"] = "participant"
        node.setdefault("type_label", "PARTICIPANT")
        node.setdefault("width", head_width)
        node.setdefault("height", head_height)
        node.setdefault("x", round(centers[identifier] - float(node["width"]) / 2, 2))
        node.setdefault("y", head_y)
        nodes.append(node)
        centers[identifier] = float(node["x"]) + float(node["width"]) / 2

    message_rows: List[Tuple[Mapping[str, object], str, str, str, float]] = []
    current_y = head_y + head_height + 52
    for index, raw in enumerate(messages):
        path = f"messages[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        if bool(item.get("return")) and bool(item.get("async")):
            _fail(path, "return and async cannot both be true")
        raw_type = (
            "return"
            if bool(item.get("return"))
            else "async"
            if bool(item.get("async"))
            else item.get("type", item.get("message_type", "sync"))
        )
        token = str(raw_type).strip().lower().replace("_", "-")
        message_type = _MESSAGE_TYPES.get(token)
        if message_type is None:
            _fail(f"{path}.type", "must be sync, async, or return")
        message_rows.append((item, source, target, message_type, current_y))
        current_y += 66 if source == target else 50

    lifeline_bottom = max(current_y + 16, head_y + head_height + 150)
    enabled_lifelines = set(seen)
    lifeline_overrides: Dict[str, Mapping[str, object]] = {}
    if isinstance(lifeline_spec, bool):
        if not lifeline_spec:
            enabled_lifelines.clear()
    elif lifeline_spec is not None:
        entries = _list(lifeline_spec, "lifelines")
        enabled_lifelines.clear()
        for index, raw in enumerate(entries):
            path = f"lifelines[{index}]"
            if isinstance(raw, str):
                identifier = _string(raw, path)
                item = {}
            else:
                item = _mapping(raw, path)
                identifier = _string(item.get("participant", item.get("id")), f"{path}.participant")
            if identifier not in seen:
                _fail(f"{path}.participant", f"references unknown participant {identifier!r}")
            enabled_lifelines.add(identifier)
            lifeline_overrides[identifier] = item
    elif lifeline_spec is not None and not isinstance(lifeline_spec, (list, bool)):
        _fail("lifelines", "must be a boolean or an array")

    arrows: List[Dict[str, object]] = []
    for identifier in seen:
        if identifier not in enabled_lifelines:
            continue
        override = lifeline_overrides.get(identifier, {})
        x = centers[identifier]
        start = override.get("start_y", head_y + head_height)
        end = override.get("end_y", lifeline_bottom)
        start_y = _number(start, f"lifelines[{identifier}].start_y")
        end_y = _number(end, f"lifelines[{identifier}].end_y")
        if end_y <= start_y:
            _fail(f"lifelines[{identifier}].end_y", "must be greater than start_y")
        arrows.append(
            {
                "x1": x,
                "y1": start_y,
                "x2": x,
                "y2": end_y,
                "flow": "neutral",
                "curve": "polyline",
                "dashed": bool(override.get("dashed", True)),
                "marker_end": False,
                "stroke_width": 1.35,
                "semantic_type": "lifeline",
                "participant": identifier,
            }
        )

    for index, (item, source, target, message_type, y) in enumerate(message_rows):
        path = f"messages[{index}]"
        arrow = copy.deepcopy(dict(item))
        for key in ("from", "to", "source", "target", "return", "async", "type", "message_type", "activate"):
            arrow.pop(key, None)
        arrow.update(
            {
                "x1": centers[source],
                "y1": y,
                "x2": centers[target],
                "y2": y + (30 if source == target else 0),
                "semantic_type": "message",
                "semantic_source": source,
                "semantic_target": target,
                "sequence_message_type": message_type,
                "flow": "async" if message_type == "async" else "feedback" if message_type == "return" else "control",
            }
        )
        if "label" in item:
            arrow["label"] = _string(item.get("label"), f"{path}.label", required=False)
        if message_type == "return":
            arrow["dashed"] = True
        if source == target:
            loop_x = centers[source] + 54
            arrow["route_points"] = [[loop_x, y], [loop_x, y + 30]]
        arrows.append(arrow)
        if bool(item.get("activate")):
            act_id = _safe_id("act", f"{target}_{index}", index, set(seen))
            seen[act_id] = f"{path}.activate"
            nodes.append(
                {
                    "id": act_id,
                    "label": "",
                    "kind": "rect",
                    "semantic_type": "activation",
                    "x": round(centers[target] - 7.0, 2),
                    "y": round(y, 2),
                    "width": 14,
                    "height": 34 if source != target else 32,
                }
            )

    containers = list(copy.deepcopy(result.get("containers", [])))
    for f_idx, raw_frag in enumerate(fragments_raw):
        fpath = f"fragments[{f_idx}]"
        frag = _mapping(raw_frag, fpath)
        fkind = _string(frag.get("kind", "alt"), f"{fpath}.kind").upper()
        flabel = _string(frag.get("label"), f"{fpath}.label", required=False)
        if message_rows:
            s_i = max(0, min(len(message_rows) - 1, int(frag.get("start_step", 0))))
            e_i = max(s_i, min(len(message_rows) - 1, int(frag.get("end_step", len(message_rows) - 1))))
            fy0 = message_rows[s_i][4] - 28.0
            fy1 = message_rows[e_i][4] + 24.0
        else:
            fy0, fy1 = head_y + head_height + 24.0, lifeline_bottom - 20.0
        containers.append(
            {
                "id": _safe_id("frag", f"{fkind}_{f_idx}", f_idx),
                "kind": "section",
                "label": f"{fkind} [{flabel}]" if flabel else fkind,
                "x": 28,
                "y": round(fy0, 2),
                "width": round(width - 56, 2),
                "height": round(max(46.0, fy1 - fy0), 2),
            }
        )

    result["containers"] = containers
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = max(float(result.get("height", 0)), lifeline_bottom + 50)
    return result


_STATE_TYPES = {
    "state": "state",
    "normal": "state",
    "initial": "initial",
    "start": "initial",
    "initial-state": "initial",
    "final": "final",
    "end": "final",
    "final-state": "final",
}


def _prepare_state_machine(data: Mapping[str, object]) -> Dict[str, object]:
    if "states" not in data and "transitions" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with states/transitions")
    states = _list(data.get("states"), "states", required=True)
    transitions = _list(data.get("transitions", []), "transitions")
    result = _base(data, ("states", "transitions"))
    seen: Dict[str, str] = {}
    nodes: List[Dict[str, object]] = []
    for index, raw in enumerate(states):
        path = f"states[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        token = str(item.get("type", item.get("state_type", "state"))).strip().lower().replace("_", "-")
        state_type = _STATE_TYPES.get(token)
        if state_type is None:
            _fail(f"{path}.type", "must be initial, state, or final")
        node = copy.deepcopy(dict(item))
        node.pop("type", None)
        node.pop("state_type", None)
        node["id"] = identifier
        node["semantic_type"] = state_type
        if state_type == "initial":
            node["kind"] = "initial"
            node["label"] = _label(item, path, default="", required=False)
            node.setdefault("width", 28)
            node.setdefault("height", 28)
        elif state_type == "final":
            node["kind"] = "final"
            node["label"] = _label(item, path, default="", required=False)
            node.setdefault("width", 34)
            node.setdefault("height", 34)
        else:
            node["kind"] = "state"
            node["label"] = _label(item, path)
            node.setdefault("width", 178)
            node.setdefault("height", 68)
            node.setdefault("type_label", "STATE")
        nodes.append(node)

    arrows: List[Dict[str, object]] = []
    edges: List[Tuple[str, str]] = []
    for index, raw in enumerate(transitions):
        path = f"transitions[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        edges.append((source, target))
        guard = _string(item.get("guard"), f"{path}.guard", required=False) if "guard" in item else ""
        action = _string(item.get("action"), f"{path}.action", required=False) if "action" in item else ""
        explicit_label = _string(item.get("label"), f"{path}.label", required=False) if "label" in item else ""
        composed = explicit_label
        if not composed and guard:
            composed = f"[{guard}]"
        if action:
            composed = f"{composed} / {action}" if composed else action
        arrow = copy.deepcopy(dict(item))
        for key in ("from", "to", "guard", "action"):
            arrow.pop(key, None)
        arrow["source"] = source
        arrow["target"] = target
        arrow["label"] = composed
        arrow.setdefault("flow", "control")
        arrow["semantic_type"] = "transition"
        arrows.append(arrow)

    width = float(result.get("width", 960))
    width, height = _layered_layout(nodes, edges, canvas_width=width)
    node_map = {str(node["id"]): node for node in nodes}
    for arrow in arrows:
        if arrow["source"] == arrow["target"]:
            node = node_map[str(arrow["source"])]
            x, y = float(node["x"]), float(node["y"])
            node_width, node_height = _node_size(node)
            arrow.setdefault("source_port", "right")
            arrow.setdefault("target_port", "bottom")
            arrow.setdefault(
                "route_points",
                [
                    [x + node_width + 44, y + node_height / 2],
                    [x + node_width + 44, y + node_height + 42],
                    [x + node_width / 2, y + node_height + 42],
                ],
            )
        else:
            _set_ports(arrow, node_map)
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = max(float(result.get("height", 0)), height)
    return result


_KEY_TYPES = {"", "PK", "FK", "UK", "PK/FK", "FK/PK"}


def _normalize_attribute(raw: object, path: str) -> Dict[str, object]:
    if isinstance(raw, str):
        return {"name": _string(raw, path), "key": "", "type": ""}
    item = _mapping(raw, path)
    name = _string(item.get("name"), f"{path}.name")
    key = _string(item.get("key"), f"{path}.key", required=False).upper()
    if key not in _KEY_TYPES:
        _fail(f"{path}.key", "must be PK, FK, UK, PK/FK, or empty")
    attribute_type = _string(item.get("type"), f"{path}.type", required=False)
    result = copy.deepcopy(dict(item))
    result.update({"name": name, "key": key, "type": attribute_type})
    return result


def _cardinality(value: object, path: str) -> str:
    result = _string(value, path, required=False)
    if len(result) > 24:
        _fail(path, "must be 24 characters or fewer")
    return result


def _er_marker_for_cardinality(raw: str) -> Optional[str]:
    token = raw.strip().upper().replace(" ", "")
    if token in {"1", "1..1", "ONE"}:
        return "erOne"
    if token in {"*", "N", "M", "1..*", "1..N", "1..M", "MANY"}:
        return "erMany"
    if token in {"0..1", "0..ONE"}:
        return "erZeroOne"
    if token in {"0..*", "0..N", "0..M", "0..MANY"}:
        return "erZeroMany"
    return None


def _prepare_er(data: Mapping[str, object]) -> Dict[str, object]:
    if "entities" not in data and "relationships" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with entities/relationships")
    entities = _list(data.get("entities"), "entities", required=True)
    relationships = _list(data.get("relationships", []), "relationships")
    result = _base(data, ("entities", "relationships"))
    seen: Dict[str, str] = {}
    nodes: List[Dict[str, object]] = []
    for index, raw in enumerate(entities):
        path = f"entities[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        attributes = [
            _normalize_attribute(attribute, f"{path}.attributes[{attribute_index}]")
            for attribute_index, attribute in enumerate(_list(item.get("attributes", []), f"{path}.attributes"))
        ]
        lines = []
        for attribute in attributes:
            prefix = f"{attribute['key']} " if attribute["key"] else ""
            suffix = f": {attribute['type']}" if attribute["type"] else ""
            lines.append(f"{prefix}{attribute['name']}{suffix}")
        node = copy.deepcopy(dict(item))
        node["id"] = identifier
        node["label"] = _label(item, path)
        node["kind"] = "entity"
        node["semantic_type"] = "entity"
        node["attributes"] = attributes
        node.setdefault("type_label", "ENTITY")
        node.setdefault("sublabel", "\n".join(lines))
        longest = max([len(str(node["label"])), *(len(line) for line in lines)], default=12)
        node.setdefault("width", min(310, max(210, longest * 7 + 42)))
        node.setdefault("height", max(88, 54 + len(attributes) * 22))
        nodes.append(node)

    arrows: List[Dict[str, object]] = []
    edges: List[Tuple[str, str]] = []
    for index, raw in enumerate(relationships):
        path = f"relationships[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        edges.append((source, target))
        left = _cardinality(item.get("from_cardinality"), f"{path}.from_cardinality") if "from_cardinality" in item else ""
        right = _cardinality(item.get("to_cardinality"), f"{path}.to_cardinality") if "to_cardinality" in item else ""
        raw_cardinality = item.get("cardinality")
        if raw_cardinality is not None:
            if isinstance(raw_cardinality, list):
                if len(raw_cardinality) != 2:
                    _fail(f"{path}.cardinality", "array form must contain exactly two values")
                left = _cardinality(raw_cardinality[0], f"{path}.cardinality[0]")
                right = _cardinality(raw_cardinality[1], f"{path}.cardinality[1]")
                cardinality_text = f"{left} — {right}".strip(" —")
            else:
                cardinality_text = _cardinality(raw_cardinality, f"{path}.cardinality")
        else:
            cardinality_text = f"{left} — {right}".strip(" —")
        relation_label = _string(item.get("label", item.get("name")), f"{path}.label", required=False)
        display_label = cardinality_text
        if relation_label:
            display_label = f"{display_label} · {relation_label}" if display_label else relation_label
        arrow = copy.deepcopy(dict(item))
        for key in ("from", "to", "from_cardinality", "to_cardinality", "cardinality", "name"):
            arrow.pop(key, None)
        ms_marker = _er_marker_for_cardinality(left)
        me_marker = _er_marker_for_cardinality(right)
        arrow.update(
            {
                "source": source,
                "target": target,
                "label": display_label,
                "flow": "neutral",
                "marker_end": bool(me_marker),
                "semantic_type": "relationship",
                "from_cardinality": left,
                "to_cardinality": right,
            }
        )
        if ms_marker:
            arrow["marker_start"] = ms_marker
        if me_marker:
            arrow["marker"] = me_marker
        arrows.append(arrow)
    width = float(result.get("width", 960))
    width, height = _layered_layout(nodes, edges, canvas_width=width, vertical_gap=110)
    node_map = {str(node["id"]): node for node in nodes}
    for arrow in arrows:
        _set_ports(arrow, node_map)
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = max(float(result.get("height", 0)), height)
    return result


_USE_CASE_RELATIONS = {
    "association": "association",
    "associate": "association",
    "include": "include",
    "includes": "include",
    "extend": "extend",
    "extends": "extend",
}


def _prepare_use_case(data: Mapping[str, object]) -> Dict[str, object]:
    case_key = "use_cases" if "use_cases" in data else "useCases" if "useCases" in data else None
    relation_key = "relations" if "relations" in data else "relationships"
    if "actors" not in data and case_key is None:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with actors/use_cases")
    actors = _list(data.get("actors"), "actors", required=True)
    use_cases = _list(data.get(case_key) if case_key else None, case_key or "use_cases", required=True)
    relations = _list(data.get(relation_key, []), relation_key)
    result = _base(data, ("actors", "use_cases", "useCases", "relations", "relationships", "system"))
    width = max(float(result.get("width", 960)), 760)
    seen: Dict[str, str] = {}
    actor_ids = set()
    case_ids = set()
    nodes: List[Dict[str, object]] = []
    left_actors: List[Tuple[str, Mapping[str, object], str]] = []
    right_actors: List[Tuple[str, Mapping[str, object], str]] = []
    for index, raw in enumerate(actors):
        path = f"actors[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        actor_ids.add(identifier)
        side = str(item.get("side", "left")).strip().lower()
        if side not in {"left", "right"}:
            _fail(f"{path}.side", "must be left or right")
        target = right_actors if side == "right" else left_actors
        target.append((identifier, item, _label(item, path)))

    case_items: List[Tuple[str, Mapping[str, object], str]] = []
    for index, raw in enumerate(use_cases):
        path = f"{case_key or 'use_cases'}[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        case_ids.add(identifier)
        case_items.append((identifier, item, _label(item, path)))

    case_width = 230.0
    case_height = 62.0
    case_gap = 34.0
    case_x = (width - case_width) / 2
    start_y = 132.0
    for index, (identifier, item, label) in enumerate(case_items):
        node = copy.deepcopy(dict(item))
        node.update(
            {
                "id": identifier,
                "label": label,
                "kind": "use-case",
                "semantic_type": "use-case",
            }
        )
        node.setdefault("width", case_width)
        node.setdefault("height", case_height)
        node.setdefault("x", case_x)
        node.setdefault("y", start_y + index * (case_height + case_gap))
        nodes.append(node)
    vertical_span = max(1, len(case_items)) * (case_height + case_gap)

    for side_items, default_x in ((left_actors, 46.0), (right_actors, width - 166.0)):
        actor_gap = vertical_span / max(1, len(side_items))
        for index, (identifier, item, label) in enumerate(side_items):
            node = copy.deepcopy(dict(item))
            node.update(
                {
                    "id": identifier,
                    "label": label,
                    "kind": "actor",
                    "semantic_type": "actor",
                }
            )
            node.setdefault("width", 120)
            node.setdefault("height", 92)
            node.setdefault("x", default_x)
            node.setdefault("y", start_y + index * actor_gap)
            nodes.append(node)

    arrows: List[Dict[str, object]] = []
    for index, raw in enumerate(relations):
        path = f"{relation_key}[{index}]"
        item = _mapping(raw, path)
        source, target = _relation_ends(item, path, seen)
        token = str(item.get("type", "association")).strip().lower().replace("_", "-")
        relation_type = _USE_CASE_RELATIONS.get(token)
        if relation_type is None:
            _fail(f"{path}.type", "must be association, include, or extend")
        if relation_type == "association":
            if not ((source in actor_ids and target in case_ids) or (target in actor_ids and source in case_ids)):
                _fail(path, "association must connect one actor and one use case")
        elif source not in case_ids or target not in case_ids:
            _fail(path, f"{relation_type} must connect two use cases")
        explicit = _string(item.get("label"), f"{path}.label", required=False) if "label" in item else ""
        label = explicit
        if relation_type in {"include", "extend"}:
            stereotype = f"«{relation_type}»"
            label = f"{stereotype} {explicit}".strip()
        arrow = copy.deepcopy(dict(item))
        for key in ("from", "to", "type"):
            arrow.pop(key, None)
        arrow.update(
            {
                "source": source,
                "target": target,
                "label": label,
                "flow": "neutral" if relation_type == "association" else "control",
                "marker_end": relation_type != "association",
                "dashed": relation_type in {"include", "extend"},
                "semantic_type": relation_type,
            }
        )
        arrows.append(arrow)

    system = data.get("system")
    containers = list(copy.deepcopy(result.get("containers", [])))
    if system is not None:
        if isinstance(system, str):
            system_label = _string(system, "system")
            system_options: Mapping[str, object] = {}
        else:
            system_options = _mapping(system, "system")
            system_label = _label(system_options, "system")
        container = copy.deepcopy(dict(system_options))
        container.update(
            {
                "label": system_label,
                "x": case_x - 42,
                "y": start_y - 42,
                "width": case_width + 84,
                "height": max(case_height + 84, len(case_items) * (case_height + case_gap) + 34),
            }
        )
        containers.append(container)
    node_map = {str(node["id"]): node for node in nodes}
    for arrow in arrows:
        _set_ports(arrow, node_map)
    result["containers"] = containers
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = max(
        float(result.get("height", 0)),
        start_y + max(1, len(case_items)) * (case_height + case_gap) + 70,
    )
    return result


def _prepare_timeline(data: Mapping[str, object]) -> Dict[str, object]:
    phase_key = "phases" if "phases" in data else "horizons" if "horizons" in data else None
    if "events" not in data and phase_key is not None:
        raw_phases = _list(data.get(phase_key), phase_key, required=True)
        converted_events: List[Dict[str, object]] = []
        for idx_p, raw_p in enumerate(raw_phases):
            ppath = f"{phase_key}[{idx_p}]"
            pitem = _mapping(raw_p, ppath)
            pid = str(pitem.get("id") or _safe_id("phase", pitem.get("phase", ""), idx_p))
            pdate = _string(pitem.get("date", pitem.get("timeframe", pitem.get("phase", ""))), f"{ppath}.date", required=False)
            pdesc = _string(pitem.get("description", pitem.get("desc", "")), f"{ppath}.desc", required=False)
            pkpi = _string(pitem.get("kpi"), f"{ppath}.kpi", required=False)
            sub_parts = [part for part in (pdesc, pkpi) if part]
            ev: Dict[str, object] = {
                "id": pid,
                "label": _label(pitem, ppath),
                "time": pdate or f"Phase {idx_p + 1}",
                "description": " | ".join(sub_parts),
            }
            converted_events.append(ev)
        patched = _base(data, (phase_key,))
        patched["events"] = converted_events
        return _prepare_timeline(patched)
    if "events" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with timeline events")
    events = _list(data.get("events"), "events", required=True)
    result = _base(data, ("events",))
    orientation = str(data.get("orientation", "horizontal")).strip().lower()
    if orientation != "horizontal":
        _fail("orientation", "only horizontal timelines are supported")
    seen: Dict[str, str] = {}
    normalized: List[Tuple[str, Mapping[str, object], str, str, str]] = []
    for index, raw in enumerate(events):
        path = f"events[{index}]"
        item = _mapping(raw, path)
        identifier = _item_id(item, path)
        _check_unique(identifier, f"{path}.id", seen)
        label = _label(item, path)
        time = _string(
            item.get("time", item.get("date", item.get("timestamp"))),
            f"{path}.time",
            required=False,
        )
        description = _string(item.get("description"), f"{path}.description", required=False)
        normalized.append((identifier, item, label, time, description))

    event_width = 176.0
    gap = 72.0
    margin = 72.0
    width = max(float(result.get("width", 960)), margin * 2 + len(events) * event_width + max(0, len(events) - 1) * gap)
    axis_y = 360.0
    nodes: List[Dict[str, object]] = []
    arrows: List[Dict[str, object]] = [
        {
            "x1": margin,
            "y1": axis_y,
            "x2": width - margin,
            "y2": axis_y,
            "flow": "neutral",
            "marker_end": False,
            "stroke_width": 2.2,
            "semantic_type": "timeline-axis",
        }
    ]
    available = width - 2 * margin
    step = available / max(1, len(events) - 1)
    for index, (identifier, item, label, time, description) in enumerate(normalized):
        center_x = width / 2 if len(events) == 1 else margin + index * step
        above = index % 2 == 0
        node_y = axis_y - 146 if above else axis_y + 54
        node = copy.deepcopy(dict(item))
        for key in ("time", "date", "timestamp", "description"):
            node.pop(key, None)
        node.update(
            {
                "id": identifier,
                "label": label,
                "kind": "timeline-event",
                "semantic_type": "timeline-event",
                "x": round(center_x - event_width / 2, 2),
                "y": node_y,
                "width": event_width,
                "height": 82,
                "type_label": time or "EVENT",
                "sublabel": description,
            }
        )
        nodes.append(node)
        connector_start = node_y + 82 if above else node_y
        arrows.append(
            {
                "x1": center_x,
                "y1": connector_start,
                "x2": center_x,
                "y2": axis_y,
                "flow": "neutral",
                "marker_end": False,
                "stroke_width": 1.4,
                "semantic_type": "timeline-connector",
                "event": identifier,
            }
        )
        nodes.append(
            {
                "id": f"__timeline_marker_{identifier}",
                "label": "",
                "kind": "milestone",
                "semantic_type": "milestone",
                "x": center_x - 7,
                "y": axis_y - 7,
                "width": 14,
                "height": 14,
            }
        )
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = max(float(result.get("height", 0)), 560)
    return result


def _prepare_deployment_topology(data: Mapping[str, object]) -> Dict[str, object]:
    zone_key = "zones" if "zones" in data else "groups" if "groups" in data else None
    if zone_key is None:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with deployment zones")
    zones = _list(data.get(zone_key), zone_key, required=True)
    link_key = "links" if "links" in data else "connections"
    links = _list(data.get(link_key, []), link_key)
    result = _base(data, (zone_key, "links", "connections"))

    used_ids: set = set()
    containers: List[Dict[str, object]] = []
    nodes: List[Dict[str, object]] = []
    seen_nodes: Dict[str, str] = {}
    cur_x = 42.0
    top_y = 128.0
    zone_gap = 46.0
    node_h = 84.0
    r_gap = 28.0
    c_gap = 24.0
    max_zone_bottom = top_y + 220.0

    zone_layouts: List[Tuple[str, str, str, List[Mapping[str, object]], int, float]] = []
    for zi, raw_z in enumerate(zones):
        zpath = f"{zone_key}[{zi}]"
        zitem = _mapping(raw_z, zpath)
        zid = _safe_id("zone", zitem.get("id"), zi, used_ids)
        zlabel = _label(zitem, zpath)
        zbadge = _string(zitem.get("badge", zitem.get("subtitle")), f"{zpath}.badge", required=False)
        znodes = [_mapping(n, f"{zpath}.nodes[{ni}]") for ni, n in enumerate(_list(zitem.get("nodes", []), f"{zpath}.nodes"))]
        cols = 2 if len(znodes) >= 4 else 1
        zw = 430.0 if cols == 2 else 256.0
        zone_layouts.append((zid, zlabel, zbadge, znodes, cols, zw))

    max_rows = max((math.ceil(len(zn) / cols) for _, _, _, zn, cols, _ in zone_layouts), default=1)
    zone_h = max(250.0, 66.0 + max_rows * node_h + max(0, max_rows - 1) * r_gap + 28.0)

    for zi, (zid, zlabel, zbadge, znodes, cols, zw) in enumerate(zone_layouts):
        containers.append(
            {
                "id": zid,
                "kind": "section",
                "label": zlabel,
                "subtitle": zbadge,
                "x": round(cur_x, 2),
                "y": top_y,
                "width": zw,
                "height": zone_h,
            }
        )
        nw = (zw - 40.0 - c_gap * (cols - 1)) / cols
        rows = max(1, math.ceil(len(znodes) / cols))
        grid_h = rows * node_h + max(0, rows - 1) * r_gap
        y_start = top_y + 54.0 + max(0.0, (zone_h - 70.0 - grid_h) / 2.0)
        for ni, nd in enumerate(znodes):
            npath = f"{zone_key}[{zi}].nodes[{ni}]"
            nid = _item_id(nd, npath)
            _check_unique(nid, f"{npath}.id", seen_nodes)
            used_ids.add(nid)
            rc, cc = divmod(ni, cols)
            raw_kind = str(nd.get("kind", "service")).strip().lower()
            mapped_kind = "cylinder" if raw_kind in {"db", "database", "data-store"} else ("double_rect" if raw_kind == "cluster" else "rect")
            ha_txt = _string(nd.get("ha"), f"{npath}.ha", required=False)
            type_lbl = ha_txt or raw_kind.upper()
            node: Dict[str, object] = {
                "id": nid,
                "label": _label(nd, npath),
                "sublabel": _string(nd.get("sublabel", nd.get("sub")), f"{npath}.sublabel", required=False),
                "kind": mapped_kind,
                "type_label": type_lbl,
                "container_id": zid,
                "x": round(cur_x + 20.0 + cc * (nw + c_gap), 2),
                "y": round(y_start + rc * (node_h + r_gap), 2),
                "width": round(nw, 2),
                "height": node_h,
            }
            nodes.append(node)
        max_zone_bottom = max(max_zone_bottom, top_y + zone_h)
        cur_x += zw + zone_gap

    arrows: List[Dict[str, object]] = []
    node_map = {str(n["id"]): n for n in nodes}
    for li, raw_lk in enumerate(links):
        lpath = f"{link_key}[{li}]"
        lk = _mapping(raw_lk, lpath)
        source, target = _relation_ends(lk, lpath, seen_nodes)
        arr: Dict[str, object] = {
            "source": source,
            "target": target,
            "label": _string(lk.get("label"), f"{lpath}.label", required=False),
            "flow": str(lk.get("flow", "control")).lower(),
        }
        if lk.get("dashed"):
            arr["dashed"] = True
        if lk.get("bidirectional"):
            arr["marker_start"] = True
        _set_ports(arr, node_map)
        arrows.append(arr)

    result["containers"] = containers
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = max(float(result.get("width", 0)), cur_x - zone_gap + 42.0)
    result["height"] = max(float(result.get("height", 0)), max_zone_bottom + 46.0)
    return result


_SWIMLANE_KINDS = {
    "start": ("terminator", "START"),
    "end": ("terminator", "END"),
    "subprocess": ("double_rect", "SUBPROCESS"),
    "decision": ("diamond", "DECISION"),
    "xor": ("diamond", "XOR"),
    "gateway-xor": ("diamond", "XOR"),
    "and": ("diamond", "AND"),
    "gateway-and": ("diamond", "AND"),
    "or": ("diamond", "OR"),
    "gateway-or": ("diamond", "OR"),
    "hitl": ("diamond", "HITL"),
    "event": ("circle", "EVENT"),
    "timer": ("circle", "TIMER"),
    "process": ("process", "PROCESS"),
    "task": ("process", "TASK"),
}


def _prepare_swimlane(data: Mapping[str, object]) -> Dict[str, object]:
    if "lanes" not in data and "steps" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with swimlane lanes/steps")
    raw_lanes = _list(data.get("lanes"), "lanes", required=True)
    step_key = "steps" if "steps" in data else "nodes"
    flow_key = "flows" if "flows" in data else "edges"
    raw_steps = _list(data.get(step_key), step_key, required=True)
    raw_flows = _list(data.get(flow_key, []), flow_key)
    result = _base(data, ("lanes", "steps", "flows", "edges"))

    lane_labels: List[str] = []
    for li, rl in enumerate(raw_lanes):
        if isinstance(rl, str):
            lane_labels.append(_string(rl, f"lanes[{li}]"))
        else:
            lm = _mapping(rl, f"lanes[{li}]")
            lane_labels.append(_label(lm, f"lanes[{li}]"))

    seen: Dict[str, str] = {}
    parsed_steps: List[Tuple[str, Mapping[str, object], int, Optional[int], str, str, str]] = []
    for si, rs in enumerate(raw_steps):
        spath = f"{step_key}[{si}]"
        item = _mapping(rs, spath)
        sid = _item_id(item, spath)
        _check_unique(sid, f"{spath}.id", seen)
        lane_idx = int(item.get("lane", 0))
        if lane_idx < 0 or lane_idx >= len(lane_labels):
            _fail(f"{spath}.lane", f"lane index {lane_idx} out of range 0..{len(lane_labels) - 1}")
        col_idx = int(item["col"]) if "col" in item else None
        raw_t = str(item.get("type", item.get("kind", "process"))).strip().lower().replace("_", "-")
        if raw_t not in _SWIMLANE_KINDS:
            _fail(f"{spath}.type", f"unsupported swimlane step type {raw_t!r}")
        mapped_kind, type_lbl = _SWIMLANE_KINDS[raw_t]
        parsed_steps.append((sid, item, lane_idx, col_idx, mapped_kind, type_lbl, _label(item, spath)))

    # Auto-assign column index via BFS topological rank if any step omitted col
    edges_raw: List[Tuple[str, str, Mapping[str, object], str]] = []
    outgoing: Dict[str, List[str]] = {sid: [] for sid in seen}
    indeg: Dict[str, int] = {sid: 0 for sid in seen}
    for fi, rf in enumerate(raw_flows):
        fpath = f"{flow_key}[{fi}]"
        fitem = _mapping(rf, fpath)
        src, tgt = _relation_ends(fitem, fpath, seen)
        edges_raw.append((src, tgt, fitem, fpath))
        if src != tgt:
            outgoing[src].append(tgt)
            indeg[tgt] += 1

    ranks: Dict[str, int] = {sid: 0 for sid in seen}
    q = deque(sid for sid, d in indeg.items() if d == 0)
    visited = set()
    while q:
        u = q.popleft()
        visited.add(u)
        for v in outgoing[u]:
            ranks[v] = max(ranks[v], ranks[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    for sid in seen:
        if sid not in visited:
            ranks[sid] = max(ranks.values(), default=0)

    col_map: Dict[str, int] = {}
    for sid, _, _, col_idx, _, _, _ in parsed_steps:
        col_map[sid] = col_idx if col_idx is not None else ranks[sid]
    max_col = max(col_map.values(), default=0)
    n_cols = max(2, max_col + 1)

    lane_x = 168.0
    col_w = 220.0
    lane_w = max(760.0, n_cols * col_w + 40.0)
    lane_h = 132.0
    top_y = 124.0

    used_cids = set(seen)
    containers: List[Dict[str, object]] = []
    for li, lname in enumerate(lane_labels):
        cid = _safe_id("lane", li + 1, li, used_cids)
        containers.append(
            {
                "id": cid,
                "kind": "swimlane",
                "label": "",
                "side_label": lname,
                "side_label_x": lane_x - 16.0,
                "side_label_anchor": "end",
                "x": lane_x,
                "y": round(top_y + li * lane_h, 2),
                "width": lane_w,
                "height": lane_h,
            }
        )

    nodes: List[Dict[str, object]] = []
    node_col: Dict[str, int] = {}
    for sid, item, lane_idx, _, mapped_kind, type_lbl, lbl in parsed_steps:
        ci = col_map[sid]
        node_col[sid] = ci
        cx = lane_x + 20.0 + (ci + 0.5) * ((lane_w - 40.0) / n_cols)
        cy = top_y + (lane_idx + 0.5) * lane_h
        nw = 166.0 if mapped_kind != "diamond" else 172.0
        nh = 60.0 if mapped_kind not in {"diamond", "circle"} else 88.0
        if mapped_kind == "circle":
            nw = 96.0
        nodes.append(
            {
                "id": sid,
                "label": lbl,
                "kind": mapped_kind,
                "type_label": type_lbl,
                "container_id": containers[lane_idx]["id"],
                "x": round(cx - nw / 2.0, 2),
                "y": round(cy - nh / 2.0, 2),
                "width": nw,
                "height": nh,
            }
        )

    node_map = {str(n["id"]): n for n in nodes}
    arrows: List[Dict[str, object]] = []
    for src, tgt, fitem, fpath in edges_raw:
        arr: Dict[str, object] = {
            "source": src,
            "target": tgt,
            "label": _string(fitem.get("label"), f"{fpath}.label", required=False),
            "flow": str(fitem.get("flow", "control")).lower(),
        }
        if node_col[tgt] < node_col[src]:
            sn, tn = node_map[src], node_map[tgt]
            det_y = max(float(sn["y"]) + float(sn["height"]), float(tn["y"]) + float(tn["height"])) + 22.0
            arr["source_port"] = "bottom"
            arr["target_port"] = "bottom"
            arr["route_points"] = [
                [round(float(sn["x"]) + float(sn["width"]) / 2.0, 2), round(det_y, 2)],
                [round(float(tn["x"]) + float(tn["width"]) / 2.0, 2), round(det_y, 2)],
            ]
        else:
            _set_ports(arr, node_map)
        arrows.append(arr)

    result["containers"] = containers
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = max(float(result.get("width", 0)), lane_x + lane_w + 44.0)
    result["height"] = max(float(result.get("height", 0)), top_y + len(lane_labels) * lane_h + 56.0)
    return result


def _prepare_quadrant(data: Mapping[str, object]) -> Dict[str, object]:
    if "items" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with quadrant items")
    items = _list(data.get("items"), "items", required=True)
    x_label = _string(data.get("x_label"), "x_label", required=False) or "X Axis"
    y_label = _string(data.get("y_label"), "y_label", required=False) or "Y Axis"
    quads = list(data.get("quadrants", ["", "Sweet Spot", "", ""]))
    while len(quads) < 4:
        quads.append("")
    result = _base(data, ("items", "x_label", "y_label", "quadrants"))

    px, py, pw, ph = 110.0, 146.0, 740.0, 420.0
    mx, my = px + pw / 2.0, py + ph / 2.0
    used_ids: set = set()
    containers = [
        {"id": "q_tl", "kind": "section", "label": str(quads[0]), "x": px, "y": py, "width": pw / 2, "height": ph / 2},
        {"id": "q_tr", "kind": "section", "label": str(quads[1]), "x": mx, "y": py, "width": pw / 2, "height": ph / 2},
        {"id": "q_bl", "kind": "section", "label": str(quads[2]), "x": px, "y": my, "width": pw / 2, "height": ph / 2},
        {"id": "q_br", "kind": "section", "label": str(quads[3]), "x": mx, "y": my, "width": pw / 2, "height": ph / 2},
    ]
    used_ids.update({"q_tl", "q_tr", "q_bl", "q_br"})

    nodes: List[Dict[str, object]] = [
        {"id": _safe_id("lbl", "x", 0, used_ids), "kind": "label", "label": x_label, "text_anchor": "end", "x": px + pw - 160.0, "y": py + ph + 14.0, "width": 160, "height": 22},
        {"id": _safe_id("lbl", "y", 1, used_ids), "kind": "label", "label": y_label, "text_anchor": "middle", "x": round(mx - 100.0, 2), "y": round(py - 38.0, 2), "width": 200, "height": 22},
    ]
    placed_centers: List[Tuple[float, float]] = []
    for idx, raw_it in enumerate(items):
        ipath = f"items[{idx}]"
        it = _mapping(raw_it, ipath)
        iid = _safe_id("item", it.get("id", idx), idx, used_ids)
        xv = max(8.0, min(92.0, _number(it.get("x", 50.0), f"{ipath}.x")))
        yv = max(10.0, min(90.0, _number(it.get("y", 50.0), f"{ipath}.y")))
        cx = px + (xv / 100.0) * pw
        cy = py + (1.0 - yv / 100.0) * ph
        for ocx, ocy in placed_centers:
            if abs(cx - ocx) < 130.0 and abs(cy - ocy) < 54.0:
                cy = min(py + ph - 32.0, cy + 56.0)
        placed_centers.append((cx, cy))
        nw, nh = 136.0, 46.0
        nodes.append(
            {
                "id": iid,
                "kind": "state",
                "label": _label(it, ipath),
                "x": round(cx - nw / 2.0, 2),
                "y": round(cy - nh / 2.0, 2),
                "width": nw,
                "height": nh,
            }
        )

    arrows = [
        {"x1": px, "y1": my, "x2": px + pw, "y2": my, "flow": "neutral", "dashed": True, "curve": "polyline", "marker_end": True},
        {"x1": mx, "y1": py + ph, "x2": mx, "y2": py, "flow": "neutral", "dashed": True, "curve": "polyline", "marker_end": True},
    ]
    result["containers"] = containers
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = max(float(result.get("width", 0)), 960.0)
    result["height"] = max(float(result.get("height", 0)), 640.0)
    return result


def _prepare_pyramid(data: Mapping[str, object]) -> Dict[str, object]:
    tier_key = "tiers" if "tiers" in data else "levels" if "levels" in data else None
    if tier_key is None:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with pyramid tiers")
    tiers = _list(data.get(tier_key), tier_key, required=True)
    result = _base(data, (tier_key, "callout_header"))
    n = len(tiers)
    pyr_cx = 264.0
    top_y = 128.0
    gap = 10.0
    tier_h = min(78.0, max(54.0, (420.0 - gap * max(0, n - 1)) / n))
    max_w = 420.0
    call_x = 540.0
    call_w = 376.0
    used_ids: set = set()
    nodes: List[Dict[str, object]] = []
    arrows: List[Dict[str, object]] = []

    for idx, raw_t in enumerate(tiers):
        tpath = f"{tier_key}[{idx}]"
        titem = _mapping(raw_t, tpath)
        lbl = _label(titem, tpath)
        desc = _string(titem.get("description", titem.get("desc")), f"{tpath}.desc", required=False)
        metric = _string(titem.get("metric"), f"{tpath}.metric", required=False)
        frac0 = idx / n
        frac1 = (idx + 1) / n
        w_bot = round(max(64.0, max_w * frac1), 2)
        top_ratio = round((frac0 / frac1) if frac1 > 0 else 0.0, 4)
        ty = round(top_y + idx * (tier_h + gap), 2)

        tid = _safe_id("tier", titem.get("id", idx), idx, used_ids)
        cid = _safe_id("call", idx, idx, used_ids)
        nodes.append(
            {
                "id": tid,
                "kind": "trapezoid",
                "label": lbl,
                "top_width_ratio": top_ratio,
                "x": round(pyr_cx - w_bot / 2.0, 2),
                "y": ty,
                "width": w_bot,
                "height": round(tier_h, 2),
            }
        )
        nodes.append(
            {
                "id": cid,
                "kind": "rect",
                "label": lbl,
                "sublabel": desc,
                "type_label": metric or f"TIER {idx + 1}",
                "x": call_x,
                "y": ty,
                "width": call_w,
                "height": round(tier_h, 2),
            }
        )
        slope_right_x = pyr_cx + (w_bot * top_ratio / 2.0 + w_bot / 2.0) / 2.0
        arrows.append(
            {
                "x1": round(slope_right_x, 2),
                "y1": round(ty + tier_h / 2.0, 2),
                "x2": call_x,
                "y2": round(ty + tier_h / 2.0, 2),
                "flow": "control" if idx == 0 else "neutral",
                "curve": "polyline",
                "marker_end": True,
            }
        )

    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = max(float(result.get("width", 0)), 960.0)
    result["height"] = max(float(result.get("height", 0)), top_y + n * (tier_h + gap) + 46.0)
    return result


def _prepare_radar(data: Mapping[str, object]) -> Dict[str, object]:
    if "axes" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with radar axes")
    raw_axes = _list(data.get("axes"), "axes", required=True)
    axes = [_string(a, f"axes[{i}]") for i, a in enumerate(raw_axes)]
    if len(axes) < 3:
        _fail("axes", "radar requires at least 3 axes")
    max_score = _number(data.get("max_score", 100.0), "max_score", positive=True)

    series_in: List[Tuple[str, List[float], str]] = []
    if "series" in data:
        for si, rs in enumerate(_list(data.get("series"), "series", required=True)):
            spath = f"series[{si}]"
            sm = _mapping(rs, spath)
            vals = [_number(v, f"{spath}.values[{vi}]") for vi, v in enumerate(_list(sm.get("values"), f"{spath}.values", required=True))]
            flow = str(sm.get("flow", "control" if si == 0 else "read")).lower()
            series_in.append((_label(sm, spath), vals, flow))
    else:
        b_vals = [_number(v, f"baseline_scores[{i}]") for i, v in enumerate(_list(data.get("baseline_scores", []), "baseline_scores"))]
        t_vals = [_number(v, f"target_scores[{i}]") for i, v in enumerate(_list(data.get("target_scores", []), "target_scores"))]
        if b_vals:
            series_in.append((_string(data.get("baseline_label"), "baseline_label", required=False) or "Baseline", b_vals, "neutral"))
        if t_vals:
            series_in.append((_string(data.get("target_label"), "target_label", required=False) or "Target", t_vals, "control"))
    if not series_in:
        _fail("series", "radar requires series or baseline_scores/target_scores")

    result = _base(data, ("axes", "series", "baseline_scores", "target_scores", "baseline_label", "target_label", "max_score"))
    n = len(axes)
    cx, cy, radius = 450.0, 348.0, 176.0
    used_ids: set = set()
    nodes: List[Dict[str, object]] = []
    arrows: List[Dict[str, object]] = []

    for lvl in (0.25, 0.5, 0.75, 1.0):
        pts = []
        for i in range(n):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / n
            pts.append([round(0.5 + lvl * 0.5 * math.cos(ang), 4), round(0.5 + lvl * 0.5 * math.sin(ang), 4)])
        nodes.append(
            {
                "id": _safe_id("ring", int(lvl * 100), int(lvl * 100), used_ids),
                "kind": "polygon",
                "label": "",
                "fill": "none",
                "points": pts,
                "x": cx - radius,
                "y": cy - radius,
                "width": 2 * radius,
                "height": 2 * radius,
                "stroke_width": 1.1,
            }
        )

    for i, alabel in enumerate(axes):
        ang = -math.pi / 2.0 + (2.0 * math.pi * i) / n
        ex, ey = cx + radius * math.cos(ang), cy + radius * math.sin(ang)
        arrows.append(
            {
                "x1": cx, "y1": cy, "x2": round(ex, 2), "y2": round(ey, 2),
                "flow": "neutral", "curve": "polyline", "marker_end": False, "stroke_width": 1.1,
            }
        )
        lx, ly = cx + (radius + 26.0) * math.cos(ang), cy + (radius + 26.0) * math.sin(ang)
        cos_a = math.cos(ang)
        anchor = "start" if cos_a > 0.18 else ("end" if cos_a < -0.18 else "middle")
        lw = max(84.0, _est_width(alabel, 14.0) + 12.0)
        nx = lx if anchor == "start" else (lx - lw if anchor == "end" else lx - lw / 2.0)
        nodes.append(
            {
                "id": _safe_id("axis", i, i, used_ids),
                "kind": "label",
                "label": alabel,
                "text_anchor": anchor,
                "x": round(max(24.0, min(936.0 - lw, nx)), 2),
                "y": round(ly - 11.0, 2),
                "width": round(lw, 2),
                "height": 22.0,
            }
        )

    legend_items: List[Dict[str, object]] = []
    for si, (sname, svals, sflow) in enumerate(series_in):
        pts = []
        for i in range(n):
            v = max(0.0, min(max_score, svals[i] if i < len(svals) else 0.0))
            frac = (v / max_score) * 0.5
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / n
            pts.append([round(0.5 + frac * math.cos(ang), 4), round(0.5 + frac * math.sin(ang), 4)])
        nodes.append(
            {
                "id": _safe_id("ser", si, si, used_ids),
                "kind": "polygon",
                "label": "",
                "points": pts,
                "fill_opacity": 0.22,
                "x": cx - radius,
                "y": cy - radius,
                "width": 2 * radius,
                "height": 2 * radius,
                "stroke_width": 2.4,
            }
        )
        legend_items.append({"flow": sflow if sflow in _VALID_FLOWS else "control", "label": sname})

    result["nodes"] = nodes
    result["arrows"] = arrows
    if not result.get("legend"):
        result["legend"] = legend_items
    result["width"] = max(float(result.get("width", 0)), 960.0)
    result["height"] = max(float(result.get("height", 0)), 620.0)
    return result


def _prepare_mind_map(data: Mapping[str, object]) -> Dict[str, object]:
    branch_key = "branches" if "branches" in data else "children" if "children" in data else None
    if branch_key is None and "root" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with mind-map root/branches")
    raw_root = data.get("root", "Root")
    if isinstance(raw_root, str):
        root_lbl = _string(raw_root, "root")
        root_sub = _string(data.get("root_sub"), "root_sub", required=False)
    else:
        rm = _mapping(raw_root, "root")
        root_lbl = _label(rm, "root")
        root_sub = _string(rm.get("sublabel", rm.get("sub")), "root.sublabel", required=False)
    raw_branches = _list(data.get(branch_key, []), branch_key or "branches", required=True)
    layout_val = data.get("layout", data.get("orientation", "balanced"))
    layout_mode = str(layout_val).strip().lower() if not isinstance(layout_val, Mapping) else "balanced"
    if layout_mode not in {"balanced", "right"}:
        _fail("layout", "mind-map layout must be 'balanced' or 'right'")
    is_balanced = layout_mode != "right" and len(raw_branches) >= 2
    result = _base(data, ("root", "root_sub", "branches", "children", "orientation"))
    if not isinstance(result.get("layout"), Mapping):
        result.pop("layout", None)

    used_ids: set = set()
    root_id = _safe_id("root", "center", 0, used_ids)
    root_w, root_h = 186.0, (70.0 if root_sub else 56.0)
    left_b: List[Tuple[int, Mapping[str, object]]] = []
    right_b: List[Tuple[int, Mapping[str, object]]] = []
    for bi, rb in enumerate(raw_branches):
        bm = _mapping(rb, f"{branch_key}[{bi}]")
        side = str(bm.get("side", "")).strip().lower()
        if side == "left":
            left_b.append((bi, bm))
        elif side == "right":
            right_b.append((bi, bm))
        elif is_balanced and bi % 2 == 1:
            left_b.append((bi, bm))
        else:
            right_b.append((bi, bm))

    max_leaves = max(
        sum(max(1, len(bm.get("children", []))) for _, bm in right_b),
        sum(max(1, len(bm.get("children", []))) for _, bm in left_b),
        3,
    )
    height = max(float(result.get("height", 0)), 156.0 + max_leaves * 54.0)
    width = max(float(result.get("width", 0)), 1120.0 if is_balanced else 960.0)
    root_cx = width / 2.0 if is_balanced else 150.0
    root_cy = (116.0 + height - 36.0) / 2.0

    nodes: List[Dict[str, object]] = [
        {
            "id": root_id,
            "kind": "terminator",
            "label": root_lbl,
            "sublabel": root_sub,
            "x": round(root_cx - root_w / 2.0, 2),
            "y": round(root_cy - root_h / 2.0, 2),
            "width": root_w,
            "height": root_h,
        }
    ]
    arrows: List[Dict[str, object]] = []
    pad_top, pad_bot = 116.0, 36.0
    usable_h = height - pad_top - pad_bot

    def _layout_side(side_items: List[Tuple[int, Mapping[str, object]]], direction: int) -> None:
        if not side_items:
            return
        weights = [max(1, len(bm.get("children", []))) for _, bm in side_items]
        w_sum = sum(weights) or 1
        cur_y = pad_top
        l1_cx = root_cx + direction * (216.0 if is_balanced else 268.0)
        l2_cx = l1_cx + direction * (216.0 if is_balanced else 258.0)
        l1_w, l1_h = 160.0, 48.0
        l2_w, l2_h = 164.0, 38.0
        src_port = "right" if direction > 0 else "left"
        tgt_port = "left" if direction > 0 else "right"

        for idx_s, (bi, bm) in enumerate(side_items):
            bpath = f"{branch_key}[{bi}]"
            band_h = usable_h * (weights[idx_s] / w_sum)
            b_cy = cur_y + band_h / 2.0
            bid = _safe_id("br", bm.get("id", bi), bi, used_ids)
            nodes.append(
                {
                    "id": bid,
                    "kind": "state",
                    "label": _label(bm, bpath),
                    "x": round(l1_cx - l1_w / 2.0, 2),
                    "y": round(b_cy - l1_h / 2.0, 2),
                    "width": l1_w,
                    "height": l1_h,
                }
            )
            arrows.append(
                {
                    "source": root_id, "target": bid,
                    "source_port": src_port, "target_port": tgt_port,
                    "flow": "control", "curve": "bezier", "marker_end": False,
                }
            )
            children = list(bm.get("children", []))
            if children:
                n_ch = len(children)
                step_y = min(50.0, (band_h - 8.0) / max(1, n_ch))
                ch_top = b_cy - (step_y * (n_ch - 1)) / 2.0
                for ci, rch in enumerate(children):
                    ch_lbl = _label(rch, f"{bpath}.children[{ci}]") if isinstance(rch, Mapping) else _string(rch, f"{bpath}.children[{ci}]")
                    cy_leaf = ch_top + ci * step_y
                    cid = _safe_id("leaf", f"{bi}_{ci}", ci, used_ids)
                    nodes.append(
                        {
                            "id": cid,
                            "kind": "rect",
                            "label": ch_lbl,
                            "x": round(l2_cx - l2_w / 2.0, 2),
                            "y": round(cy_leaf - l2_h / 2.0, 2),
                            "width": l2_w,
                            "height": l2_h,
                        }
                    )
                    arrows.append(
                        {
                            "source": bid, "target": cid,
                            "source_port": src_port, "target_port": tgt_port,
                            "flow": "read", "curve": "bezier", "marker_end": False,
                        }
                    )
            cur_y += band_h

    _layout_side(right_b, 1)
    _layout_side(left_b, -1)
    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = height
    return result


def _prepare_sankey(data: Mapping[str, object]) -> Dict[str, object]:
    if "columns" not in data:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with sankey columns")
    raw_cols = _list(data.get("columns"), "columns", required=True)
    raw_links = _list(data.get("links", data.get("flows", [])), "links")
    result = _base(data, ("columns", "links", "flows"))

    n_cols = max(2, len(raw_cols))
    width = max(float(result.get("width", 0)), 1120.0)
    height = max(float(result.get("height", 0)), 560.0)
    pad_x, top_y, bot_pad = 48.0, 124.0, 48.0
    node_w = min(210.0, (width - 2 * pad_x) * 0.24)
    col_gap = (width - 2 * pad_x - n_cols * node_w) / max(1, n_cols - 1)
    avail_h = height - top_y - bot_pad

    seen: Dict[str, str] = {}
    nodes: List[Dict[str, object]] = []
    node_box: Dict[str, Tuple[float, float, float, float]] = {}

    for ci, rc in enumerate(raw_cols):
        col_items = _list(rc, f"columns[{ci}]", required=True)
        total_w = sum(max(0.1, float(_mapping(item, f"columns[{ci}][{ni}]").get("weight", 1.0))) for ni, item in enumerate(col_items)) or 1.0
        gap_y = 20.0
        usable_h = avail_h - gap_y * max(0, len(col_items) - 1)
        cx = pad_x + ci * (node_w + col_gap)
        cur_y = top_y
        for ni, raw_n in enumerate(col_items):
            npath = f"columns[{ci}][{ni}]"
            nm = _mapping(raw_n, npath)
            nid = _item_id(nm, npath)
            _check_unique(nid, f"{npath}.id", seen)
            wt = max(0.1, float(nm.get("weight", 1.0)))
            nh = max(48.0, (wt / total_w) * usable_h)
            nodes.append(
                {
                    "id": nid,
                    "kind": "rect",
                    "label": _label(nm, npath),
                    "sublabel": _string(nm.get("sublabel", nm.get("sub")), f"{npath}.sublabel", required=False),
                    "x": round(cx, 2),
                    "y": round(cur_y, 2),
                    "width": round(node_w, 2),
                    "height": round(nh, 2),
                }
            )
            node_box[nid] = (cx, cur_y, node_w, nh)
            cur_y += nh + gap_y

    valid_links: List[Tuple[str, str, float, str, str]] = []
    out_sum: Dict[str, float] = {}
    in_sum: Dict[str, float] = {}
    for li, rl in enumerate(raw_links):
        lpath = f"links[{li}]"
        lm = _mapping(rl, lpath)
        src, tgt = _relation_ends(lm, lpath, seen)
        val = max(0.05, float(lm.get("value", lm.get("ratio", 1.0))))
        lbl = _string(lm.get("label"), f"{lpath}.label", required=False)
        flow = str(lm.get("flow", "read")).lower()
        valid_links.append((src, tgt, val, lbl, flow))
        out_sum[src] = out_sum.get(src, 0.0) + val
        in_sum[tgt] = in_sum.get(tgt, 0.0) + val

    out_cursor: Dict[str, float] = {nid: 0.0 for nid in node_box}
    in_cursor: Dict[str, float] = {nid: 0.0 for nid in node_box}
    arrows: List[Dict[str, object]] = []
    for src, tgt, val, lbl, flow in valid_links:
        sx, sy, sw, sh = node_box[src]
        tx, ty, _tw, th = node_box[tgt]
        s_use, t_use = sh * 0.78, th * 0.78
        s_band = s_use * (val / max(1e-6, out_sum.get(src, val)))
        t_band = t_use * (val / max(1e-6, in_sum.get(tgt, val)))
        band = max(4.0, min(s_band, t_band))
        y1 = sy + (sh - s_use) / 2.0 + out_cursor[src] + s_band / 2.0
        y2 = ty + (th - t_use) / 2.0 + in_cursor[tgt] + t_band / 2.0
        out_cursor[src] += s_band
        in_cursor[tgt] += t_band
        arrows.append(
            {
                "x1": round(sx + sw, 2),
                "y1": round(y1, 2),
                "x2": round(tx, 2),
                "y2": round(y2, 2),
                "curve": "bezier",
                "flow": flow if flow in _VALID_FLOWS else "read",
                "stroke_width": round(band, 2),
                "opacity": 0.36,
                "marker_end": False,
                "label": lbl,
            }
        )

    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = width
    result["height"] = max(height, max((y + h for _, y, _, h in node_box.values()), default=height) + 46.0)
    return result


def _prepare_gantt(data: Mapping[str, object]) -> Dict[str, object]:
    task_key = "tasks" if "tasks" in data else "items" if "items" in data else None
    if task_key is None:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with gantt tasks")
    raw_tasks = _list(data.get(task_key), task_key, required=True)
    time_labels = [str(t) for t in _list(data.get("time_labels", []), "time_labels")]
    deps = _list(data.get("dependencies", []), "dependencies")
    today_pos = _number(data["today_pos"], "today_pos") if "today_pos" in data and data["today_pos"] is not None else None
    result = _base(data, (task_key, "time_labels", "dependencies", "today_pos", "unit_label"))

    parsed_tasks: List[Tuple[str, Mapping[str, object], float, float]] = []
    seen_ids: Dict[str, str] = {}
    for ti, rt in enumerate(raw_tasks):
        tpath = f"{task_key}[{ti}]"
        tm = _mapping(rt, tpath)
        tid = str(tm.get("id") or _safe_id("task", ti, ti))
        _check_unique(tid, f"{tpath}.id", seen_ids)
        sv = _number(tm.get("start", 0.0), f"{tpath}.start")
        ev = _number(tm.get("end", sv), f"{tpath}.end")
        parsed_tasks.append((tid, tm, sv, ev))

    raw_min = min([s for _, _, s, _ in parsed_tasks] + ([today_pos] if today_pos is not None else []))
    raw_max = max([e for _, _, _, e in parsed_tasks] + ([today_pos] if today_pos is not None else []))
    if time_labels and raw_min >= 0.0 and raw_max <= float(len(time_labels)):
        t_min, t_max, slot_mode = 0.0, float(len(time_labels)), True
    else:
        t_min, t_max, slot_mode = min(0.0, raw_min), max(raw_max, raw_min + 1.0), False
        if not time_labels:
            cnt = max(4, min(8, int(round(t_max - t_min)) or 6))
            time_labels = [f"T{i + 1}" for i in range(cnt)]

    span = max(1e-6, t_max - t_min)
    plot_l, plot_r, top_y, row_h = 280.0, 1100.0, 152.0, 54.0
    plot_w = plot_r - plot_l

    def xp(val: float) -> float:
        return plot_l + ((val - t_min) / span) * plot_w

    used_ids = set(seen_ids)
    nodes: List[Dict[str, object]] = []
    arrows: List[Dict[str, object]] = []
    grid_bot = top_y + len(parsed_tasks) * row_h

    n_lbl = max(1, len(time_labels))
    for i, tl in enumerate(time_labels):
        gx = xp(float(i)) if slot_mode else plot_l + (i / n_lbl) * plot_w
        cx_lbl = xp(float(i) + 0.5) if slot_mode else plot_l + ((i + 0.5) / n_lbl) * plot_w
        nodes.append({"id": _safe_id("tgrid", i, i, used_ids), "kind": "label", "type_label": "HEADER", "label": tl, "x": round(cx_lbl - 32.0, 2), "y": round(top_y - 34.0, 2), "width": 64.0, "height": 22.0})
        arrows.append({"x1": round(gx, 2), "y1": top_y, "x2": round(gx, 2), "y2": round(grid_bot, 2), "flow": "neutral", "dashed": True, "curve": "polyline", "marker_end": False, "stroke_width": 1.1})
    arrows.append({"x1": plot_r, "y1": top_y, "x2": plot_r, "y2": round(grid_bot, 2), "flow": "neutral", "dashed": True, "curve": "polyline", "marker_end": False, "stroke_width": 1.1})

    task_coords: Dict[str, Tuple[float, float]] = {}
    for idx, (tid, tm, sv, ev) in enumerate(parsed_tasks):
        tpath = f"{task_key}[{idx}]"
        cy = top_y + (idx + 0.5) * row_h
        lbl = _label(tm, tpath)
        nodes.append({"id": _safe_id("tlbl", idx, idx, used_ids), "kind": "label", "label": lbl, "text_anchor": "start", "x": 36.0, "y": round(cy - 11.0, 2), "width": 230.0, "height": 22.0})
        is_ms = bool(tm.get("milestone", False)) or abs(ev - sv) < 1e-6
        if is_ms:
            mx = xp(sv)
            nodes.append({"id": tid, "kind": "milestone", "label": "", "x": round(mx - 12.0, 2), "y": round(cy - 12.0, 2), "width": 24.0, "height": 24.0})
            tag = _string(tm.get("tag"), f"{tpath}.tag", required=False)
            if tag:
                if mx <= plot_r - 130.0:
                    nodes.append({"id": _safe_id("mtag", idx, idx, used_ids), "kind": "label", "label": tag, "text_anchor": "start", "x": round(mx + 34.0, 2), "y": round(cy - 11.0, 2), "width": 110.0, "height": 22.0})
                else:
                    nodes.append({"id": _safe_id("mtag", idx, idx, used_ids), "kind": "label", "label": tag, "text_anchor": "end", "x": round(mx - 144.0, 2), "y": round(cy - 11.0, 2), "width": 110.0, "height": 22.0})
            task_coords[tid] = (mx + 12.0, cy)
        else:
            bx1 = xp(min(sv, ev))
            bx2 = max(bx1 + 24.0, xp(max(sv, ev)))
            prog = float(tm.get("progress", 0.0))
            bar_lbl = f"{int(round(prog))}%" if "progress" in tm and (bx2 - bx1) >= 48.0 else ""
            nodes.append({"id": tid, "kind": "bar", "label": bar_lbl, "progress": max(0.0, min(100.0, prog)), "x": round(bx1, 2), "y": round(cy - 14.0, 2), "width": round(bx2 - bx1, 2), "height": 28.0})
            task_coords[tid] = (bx2, cy)

    for di, rd in enumerate(deps):
        dpath = f"dependencies[{di}]"
        dm = _mapping(rd, dpath)
        src, tgt = _relation_ends(dm, dpath, seen_ids)
        arrows.append({"source": src, "target": tgt, "source_port": "right", "target_port": "left", "flow": "async"})

    if today_pos is not None:
        tx = xp(today_pos)
        arrows.append({"x1": round(tx, 2), "y1": top_y, "x2": round(tx, 2), "y2": round(grid_bot, 2), "flow": "feedback", "dashed": True, "curve": "polyline", "marker_end": False, "stroke_width": 2.0})
        nodes.append({"id": _safe_id("today", "lbl", 0, used_ids), "kind": "label", "type_label": "HEADER", "label": "TODAY", "x": round(tx - 36.0, 2), "y": round(grid_bot + 6.0, 2), "width": 72.0, "height": 22.0})

    result["nodes"] = nodes
    result["arrows"] = arrows
    result["width"] = max(float(result.get("width", 0)), 1160.0)
    result["height"] = max(float(result.get("height", 0)), grid_bot + 60.0)
    return result


def _prepare_burndown(data: Mapping[str, object]) -> Dict[str, object]:
    lbl_key = "labels" if "labels" in data else "days" if "days" in data else "sprints" if "sprints" in data else None
    act_key = "actual" if "actual" in data else "points" if "points" in data else None
    if lbl_key is None and act_key is None:
        return _prepare_generic(data)
    if "nodes" in data or "arrows" in data:
        _fail("nodes", "cannot be combined with burndown labels/actual")
    lbls = [_string(x, f"{lbl_key}[{i}]") for i, x in enumerate(_list(data.get(lbl_key), lbl_key or "labels", required=True))]
    raw_act = _list(data.get(act_key), act_key or "actual", required=True)
    act_vals: List[Optional[float]] = [None if v is None else _number(v, f"{act_key}[{i}]") for i, v in enumerate(raw_act)]
    n = max(2, len(lbls))
    first_act = next((v for v in act_vals if v is not None), 100.0)
    scope_total = _number(data["scope_total"], "scope_total") if "scope_total" in data and data["scope_total"] is not None else first_act
    if "ideal" in data and data["ideal"] is not None:
        raw_ideal = _list(data["ideal"], "ideal", required=True)
        ideal_vals = [_number(raw_ideal[i] if i < len(raw_ideal) else 0.0, f"ideal[{i}]") for i in range(n)]
    else:
        ideal_vals = [scope_total * (1.0 - i / max(1, n - 1)) for i in range(n)]
    fc_vals: List[Optional[float]] = []
    if "forecast" in data and data["forecast"] is not None:
        fc_vals = [None if v is None else _number(v, f"forecast[{i}]") for i, v in enumerate(_list(data["forecast"], "forecast"))]

    y_label = _string(data.get("y_label"), "y_label", required=False) or "Remaining Work"
    x_label = _string(data.get("x_label"), "x_label", required=False) or "Sprint Days"
    result = _base(data, ("labels", "days", "sprints", "actual", "points", "ideal", "scope_total", "forecast", "y_label", "x_label", "status_badge"))

    all_nums = list(ideal_vals) + [v for v in act_vals if v is not None] + [v for v in fc_vals if v is not None]
    v_max = max(all_nums + [1.0]) * 1.15
    plot_l, plot_t, plot_w, plot_h = 104.0, 140.0, 770.0, 320.0

    def xp(i: int) -> float:
        return plot_l + (i / max(1, n - 1)) * plot_w

    def yp(val: float) -> float:
        return plot_t + (1.0 - max(0.0, min(v_max, val)) / max(1e-6, v_max)) * plot_h

    used_ids: set = set()
    nodes: List[Dict[str, object]] = [
        {"id": _safe_id("lbl", "y", 0, used_ids), "kind": "label", "type_label": "HEADER", "label": y_label, "text_anchor": "start", "x": 40.0, "y": plot_t - 34.0, "width": 220.0, "height": 22.0},
        {"id": _safe_id("lbl", "x", 1, used_ids), "kind": "label", "type_label": "HEADER", "label": x_label, "text_anchor": "middle", "x": round(plot_l + plot_w / 2.0 - 110.0, 2), "y": round(plot_t + plot_h + 40.0, 2), "width": 220.0, "height": 22.0},
    ]
    arrows: List[Dict[str, object]] = [
        {"x1": plot_l, "y1": plot_t, "x2": plot_l, "y2": plot_t + plot_h, "flow": "neutral", "curve": "polyline", "marker_end": False, "stroke_width": 1.8},
        {"x1": plot_l, "y1": plot_t + plot_h, "x2": plot_l + plot_w, "y2": plot_t + plot_h, "flow": "neutral", "curve": "polyline", "marker_end": False, "stroke_width": 1.8},
    ]

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tv = v_max * frac
        gy = yp(tv)
        arrows.append({"x1": plot_l, "y1": round(gy, 2), "x2": plot_l + plot_w, "y2": round(gy, 2), "flow": "neutral", "dashed": True, "curve": "polyline", "marker_end": False, "stroke_width": 1.0})
        nodes.append({"id": _safe_id("yt", int(frac * 100), int(frac * 100), used_ids), "kind": "label", "label": f"{tv:.0f}", "text_anchor": "end", "x": 38.0, "y": round(gy - 11.0, 2), "width": 54.0, "height": 22.0})

    step_lbl = max(1, math.ceil(n / 8))
    for i, lb in enumerate(lbls):
        if i % step_lbl == 0 or i == n - 1:
            nodes.append({"id": _safe_id("xt", i, i, used_ids), "kind": "label", "label": lb, "text_anchor": "middle", "x": round(xp(i) - 28.0, 2), "y": round(plot_t + plot_h + 10.0, 2), "width": 56.0, "height": 22.0})

    ideal_pts = [(round(xp(i), 2), round(yp(ideal_vals[i]), 2)) for i in range(n)]
    arrows.append({"x1": ideal_pts[0][0], "y1": ideal_pts[0][1], "x2": ideal_pts[-1][0], "y2": ideal_pts[-1][1], "route_points": [list(p) for p in ideal_pts[1:-1]], "flow": "neutral", "dashed": True, "curve": "polyline", "marker_end": False, "stroke_width": 2.0})

    act_pts = [(round(xp(i), 2), round(yp(v), 2)) for i, v in enumerate(act_vals[:n]) if v is not None]
    if len(act_pts) >= 2:
        arrows.append({"x1": act_pts[0][0], "y1": act_pts[0][1], "x2": act_pts[-1][0], "y2": act_pts[-1][1], "route_points": [list(p) for p in act_pts[1:-1]], "flow": "control", "curve": "polyline", "marker_end": False, "stroke_width": 2.8})
    for idx_a, (ax, ay) in enumerate(act_pts):
        nodes.append({"id": _safe_id("pt", idx_a, idx_a, used_ids), "kind": "milestone", "label": "", "x": round(ax - 5.0, 2), "y": round(ay - 5.0, 2), "width": 10.0, "height": 10.0})

    fc_pts = [(round(xp(i), 2), round(yp(v), 2)) for i, v in enumerate(fc_vals[:n]) if v is not None]
    if len(fc_pts) >= 2:
        arrows.append({"x1": fc_pts[0][0], "y1": fc_pts[0][1], "x2": fc_pts[-1][0], "y2": fc_pts[-1][1], "route_points": [list(p) for p in fc_pts[1:-1]], "flow": "async", "dashed": True, "curve": "polyline", "marker_end": False, "stroke_width": 2.4})

    result["nodes"] = nodes
    result["arrows"] = arrows
    if not result.get("legend"):
        leg = [{"flow": "neutral", "dashed": True, "label": "Ideal Baseline"}, {"flow": "control", "label": "Actual Remaining"}]
        if len(fc_pts) >= 2:
            leg.append({"flow": "async", "dashed": True, "label": "Forecast"})
        result["legend"] = leg
    result["width"] = max(float(result.get("width", 0)), 960.0)
    result["height"] = max(float(result.get("height", 0)), 560.0)
    return result


_PREPARERS = {
    "architecture": _prepare_architecture,
    "data-flow": _prepare_data_flow,
    "flowchart": _prepare_flowchart,
    "sequence": _prepare_sequence,
    "state-machine": _prepare_state_machine,
    "er-diagram": _prepare_er,
    "use-case": _prepare_use_case,
    "timeline": _prepare_timeline,
    "deployment-topology": _prepare_deployment_topology,
    "swimlane": _prepare_swimlane,
    "quadrant": _prepare_quadrant,
    "pyramid": _prepare_pyramid,
    "radar": _prepare_radar,
    "mind-map": _prepare_mind_map,
    "sankey": _prepare_sankey,
    "gantt": _prepare_gantt,
    "burndown": _prepare_burndown,
}


def prepare_diagram(template_type: str, data: Mapping[str, object]) -> Dict[str, object]:
    """Validate and normalize one diagram without mutating ``data``.

    ``ValueError`` messages begin with the offending field path so callers can
    return actionable diagnostics instead of silently drawing a wrong graph.
    Legacy generic aliases (``agent``, ``memory``, ``comparison`` and network
    topology) intentionally normalize through the architecture path.
    """

    canonical = _canonical_type(template_type)
    source = _mapping(data, "data")
    declared_type = source.get("template_type")
    if declared_type is not None and _canonical_type(declared_type, "template_type") != canonical:
        _fail(
            "template_type",
            f"declares {declared_type!r} but renderer requested {template_type!r}",
        )
    prepared = _PREPARERS[canonical](source)
    # Downstream template lookup accepts canonical names only.  Always replace
    # a validated alias (for example ``flow-chart`` or ``memory``) here.
    prepared["template_type"] = canonical
    _validate_common(prepared)
    return prepared


__all__ = ["SUPPORTED_DIAGRAM_TYPES", "prepare_diagram"]
