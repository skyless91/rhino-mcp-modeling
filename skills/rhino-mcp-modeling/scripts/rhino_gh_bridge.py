# -*- coding: utf-8 -*-
"""Unified Python 3 client and Grasshopper 1 / 2 bridge for Rhino 9 MCP.

Runs from an external Python 3 environment (using stdlib http.client only)
to call RhinoMCP tools (`g1_*`, `g2_*`, `run_python`, `get_context`, etc.)
against local Rhino 9 MCP HTTP JSON-RPC servers.
"""

import argparse
import http.client
import json
import sys


def _normalize_version(version):
    v = str(version).strip().lower()
    if v in ("g1", "gh1", "1"):
        return "g1"
    if v in ("g2", "gh2", "2"):
        return "g2"
    raise ValueError("Unsupported Grasshopper version '{}'. Use 'g1' or 'g2'.".format(version))


def normalize_slider(slider, version):
    """Normalize a slider dictionary to exact GH1 ('type') or GH2 ('decimals') schema."""
    ver = _normalize_version(version)
    out = {
        "key": str(slider["key"]),
        "min": float(slider["min"]),
        "value": float(slider["value"]),
        "max": float(slider["max"]),
        "x": int(slider.get("x", 80)),
        "y": int(slider.get("y", 80)),
    }
    if slider.get("name") is not None:
        out["name"] = str(slider["name"])

    if ver == "g1":
        stype = slider.get("type")
        if stype is None:
            dec = slider.get("decimals")
            stype = "int" if dec == 0 else "float"
        if stype not in ("float", "int", "even", "odd"):
            raise ValueError("Invalid GH1 slider type '{}'. Must be float/int/even/odd.".format(stype))
        out["type"] = stype
    else:
        dec = slider.get("decimals")
        if dec is None:
            stype = slider.get("type", "float")
            dec = 0 if stype in ("int", "even", "odd") else 2
        dec_int = max(0, min(12, int(dec)))
        out["decimals"] = dec_int

    return out


def extract_placed_map(apply_result):
    """Extract {caller_key: object_guid} mapping from g1_apply_graph / g2_apply_graph results."""
    if not isinstance(apply_result, dict):
        return {}
    placed = apply_result.get("placed")
    if placed is None:
        placed = apply_result.get("Placed")
    if isinstance(placed, list):
        mapping = {}
        for item in placed:
            if not isinstance(item, dict):
                continue
            k = item.get("key") if item.get("key") is not None else item.get("Key")
            oid = item.get("id") if item.get("id") is not None else item.get("Id")
            if k is not None and oid is not None:
                mapping[str(k)] = str(oid)
        return mapping

    mapping = {}
    for k, v in apply_result.items():
        if isinstance(v, str) and k not in ("error", "Error", "phase", "Phase"):
            mapping[str(k)] = v
    return mapping


class RhinoMCPClient(object):
    """Minimal HTTP JSON-RPC client for RhinoMCP with unified GH1/GH2 helpers."""

    def __init__(self, host="127.0.0.1", port=10500, timeout=30):
        self.host = str(host)
        self.port = int(port)
        self.timeout = float(timeout)
        self._req_id = 0

    def _next_id(self):
        self._req_id += 1
        return self._req_id

    def _rpc(self, method, params=None):
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
            "params": params if params is not None else {},
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Host": "localhost:{}".format(self.port),
        }
        conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            conn.request("POST", "/", body=json.dumps(payload).encode("utf-8"), headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
        finally:
            conn.close()

        if resp.status >= 400:
            raise RuntimeError("RhinoMCP HTTP {}: {}".format(resp.status, raw))

        data = json.loads(raw)
        if "error" in data and data["error"] is not None:
            raise RuntimeError("RhinoMCP JSON-RPC error: {}".format(data["error"]))
        return data.get("result", {})

    @staticmethod
    def _unwrap_tool_result(result):
        if not isinstance(result, dict):
            return result
        content = result.get("content", [])
        parsed_blocks = []
        raw_texts = []
        for item in content:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "text":
                txt = item.get("text", "")
                raw_texts.append(txt)
                try:
                    parsed_blocks.append(json.loads(txt))
                except Exception:
                    parsed_blocks.append(txt)
            elif item.get("type") == "image":
                parsed_blocks.append({
                    "type": "image",
                    "mimeType": item.get("mimeType"),
                    "bytes_b64": len(item.get("data", "")),
                })

        if result.get("isError"):
            raise RuntimeError("RhinoMCP tool error: {}".format(" | ".join(raw_texts) or result))

        if len(parsed_blocks) == 1:
            return parsed_blocks[0]
        if len(parsed_blocks) > 1:
            return parsed_blocks
        return result

    def list_tools(self):
        """Return tool metadata and GH1/GH2 capability flags."""
        res = self._rpc("tools/list", {})
        tools = res.get("tools", [])
        names = [t.get("name", "") for t in tools]
        return {
            "count": len(names),
            "has_g1": any(n.startswith("g1_") for n in names),
            "has_g2": any(n.startswith("g2_") for n in names),
            "has_run_python": "run_python" in names,
            "has_run_csharp": "run_csharp" in names,
            "tool_names": names,
        }

    def call_tool(self, name, arguments=None):
        """Invoke any RhinoMCP tool by name and unwrap its JSON/text result."""
        res = self._rpc("tools/call", {
            "name": name,
            "arguments": arguments if arguments is not None else {},
        })
        return self._unwrap_tool_result(res)

    def get_context(self):
        return self.call_tool("get_context", {})

    def run_python(self, script):
        return self.call_tool("run_python", {"script": script})

    def run_csharp(self, script):
        return self.call_tool("run_csharp", {"script": script})

    def run_command(self, command):
        return self.call_tool("run_command", {"command": str(command)})

    def list_objects(self, **kwargs):
        return self.call_tool("list_objects", kwargs)

    def set_layer_material(
        self,
        layer,
        color=None,
        transparency=None,
        gloss=None,
        apply_to_layer_color=True,
    ):
        args = {"layer": str(layer)}
        if color is not None:
            args["color"] = str(color)
        if transparency is not None:
            args["transparency"] = float(transparency)
        if gloss is not None:
            args["gloss"] = float(gloss)
        if apply_to_layer_color is not None:
            args["applyToLayerColor"] = bool(apply_to_layer_color)
        return self.call_tool("set_layer_material", args)

    def set_camera(self, **kwargs):
        return self.call_tool("set_camera", kwargs)

    def zoom_to_object(self, ids):
        return self.call_tool("zoom_to_object", {"ids": [str(i) for i in ids]})

    def zoom_to_layer(self, layer):
        return self.call_tool("zoom_to_layer", {"layer": str(layer)})

    def open_doc(self, path, **kwargs):
        args = {"path": str(path)}
        args.update(kwargs)
        return self.call_tool("open_doc", args)

    def close_doc(self, path=None):
        args = {"path": str(path)} if path is not None else {}
        return self.call_tool("close_doc", args)

    def save_doc(self, path):
        return self.call_tool("save_doc", {"path": path})

    def get_viewport_image(self, **kwargs):
        return self.call_tool("get_viewport_image", kwargs)

    def manage_plugin_commands(self, **kwargs):
        return self.call_tool("manage_plugin_commands", kwargs)

    # --- Unified Grasshopper 1 & 2 API ---

    def gh_start(self, version="g1"):
        ver = _normalize_version(version)
        return self.call_tool("{}_start".format(ver), {})

    def gh_clear(self, version="g1", confirm=True, solve=False):
        ver = _normalize_version(version)
        return self.call_tool("{}_clear_canvas".format(ver), {
            "confirm": bool(confirm),
            "solve": bool(solve),
        })

    def gh_search(
        self,
        query,
        version="g1",
        category=None,
        subcategory=None,
        limit=10,
        include_deprecated=False,
    ):
        ver = _normalize_version(version)
        args = {
            "query": str(query),
            "limit": int(limit),
            "includeDeprecated": bool(include_deprecated),
        }
        if category is not None:
            args["category"] = str(category)
        if subcategory is not None:
            args["subcategory"] = str(subcategory)
        return self.call_tool("{}_search_components".format(ver), args)

    def gh_describe(self, name, version="g1", include_deprecated=False):
        ver = _normalize_version(version)
        return self.call_tool("{}_describe_component".format(ver), {
            "name": str(name),
            "includeDeprecated": bool(include_deprecated),
        })

    def gh_apply_graph(
        self,
        sliders,
        components,
        wires,
        version="g1",
        solve=True,
        replace=True,
        include_deprecated=False,
        includeDeprecated=None,
    ):
        ver = _normalize_version(version)
        inc_dep = bool(includeDeprecated) if includeDeprecated is not None else bool(include_deprecated)
        norm_sliders = [normalize_slider(s, ver) for s in (sliders or [])]
        norm_components = [
            {
                "key": str(c["key"]),
                "selector": str(c["selector"]),
                "x": int(c.get("x", 320)),
                "y": int(c.get("y", 80)),
            }
            for c in (components or [])
        ]
        norm_wires = [
            {
                "srcKey": str(w["srcKey"]),
                "src": str(w.get("src", "")),
                "dstKey": str(w["dstKey"]),
                "dst": str(w.get("dst", "0")),
            }
            for w in (wires or [])
        ]
        return self.call_tool("{}_apply_graph".format(ver), {
            "sliders": norm_sliders,
            "components": norm_components,
            "wires": norm_wires,
            "solve": bool(solve),
            "replace": bool(replace),
            "includeDeprecated": inc_dep,
        })

    def gh_apply_builder(self, builder, solve=True, replace=True, include_deprecated=False):
        """Apply a GraphBuilder instance directly to its target GH1 or GH2 canvas."""
        payload = builder.to_payload(
            solve=solve,
            replace=replace,
            include_deprecated=include_deprecated,
        )
        return self.gh_apply_graph(version=builder.version, **payload)

    def gh_set_preview(self, version="g1", enabled=False):
        """Toggle live Grasshopper 1 or 2 viewport preview in Rhino 9 (useful post-bake)."""
        ver = _normalize_version(version)
        flag = "True" if enabled else "False"
        if ver == "g1":
            script = (
                "import json\n"
                "import Grasshopper\n"
                "enabled = " + flag + "\n"
                "canvas = Grasshopper.Instances.ActiveCanvas\n"
                "doc = canvas.Document if canvas is not None else None\n"
                "toggled = 0\n"
                "if doc is not None:\n"
                "    mode = Grasshopper.Kernel.GH_PreviewMode.Shaded if enabled else Grasshopper.Kernel.GH_PreviewMode.Disabled\n"
                "    doc.PreviewMode = mode\n"
                "    for obj in doc.Objects:\n"
                "        if hasattr(obj, 'Hidden'):\n"
                "            obj.Hidden = (not enabled)\n"
                "            toggled += 1\n"
                "    doc.NewSolution(False)\n"
                "__rhino_doc__.Views.Redraw()\n"
                "print(json.dumps({'ok': doc is not None, 'version': 'g1', 'preview_enabled': enabled, 'toggled': toggled}))\n"
            )
        else:
            script = (
                "import json\n"
                "import Grasshopper2\n"
                "enabled = " + flag + "\n"
                "editor = Grasshopper2.UI.Editor.Instance\n"
                "canvas = editor.Canvas if editor is not None else None\n"
                "doc = canvas.Document if canvas is not None else None\n"
                "toggled = 0\n"
                "if doc is not None:\n"
                "    if hasattr(doc, 'PreviewEnabled'):\n"
                "        doc.PreviewEnabled = enabled\n"
                "    for obj in doc.Objects:\n"
                "        if hasattr(obj, 'Hidden'):\n"
                "            obj.Hidden = (not enabled)\n"
                "            toggled += 1\n"
                "        elif hasattr(obj, 'IsHidden'):\n"
                "            obj.IsHidden = (not enabled)\n"
                "            toggled += 1\n"
                "__rhino_doc__.Views.Redraw()\n"
                "print(json.dumps({'ok': doc is not None, 'version': 'g2', 'preview_enabled': enabled, 'toggled': toggled}))\n"
            )
        return self.run_python(script)

    def gh_solve(self, version="g1", zoom_views=True):
        ver = _normalize_version(version)
        if ver == "g1":
            return self.call_tool("g1_solve_graph", {"zoom_views": zoom_views})
        return self.call_tool("g2_solve_canvas", {})

    def gh_inspect(self, version="g1", include_data=True, sample_size=5):
        ver = _normalize_version(version)
        return self.call_tool("{}_get_canvas_graph".format(ver), {
            "include_data": bool(include_data),
            "sample_size": int(sample_size),
        })

    def gh_audit(self, version="g1", include_data=True, sample_size=5, zoom_views=True):
        """Solve the active GH1 or GH2 canvas and return unified error/warning diagnostics."""
        ver = _normalize_version(version)
        solve_res = self.gh_solve(version=ver, zoom_views=zoom_views)
        graph = self.gh_inspect(version=ver, include_data=include_data, sample_size=sample_size)

        errors = []
        warnings = []

        if ver == "g2" and isinstance(solve_res, dict):
            for diag in solve_res.get("Diagnostics", []) or []:
                lvl = str(diag.get("Level", "")).lower()
                entry = {
                    "id": diag.get("Id"),
                    "name": diag.get("Name") or diag.get("Nickname") or "",
                    "level": diag.get("Level"),
                    "message": diag.get("Message", ""),
                }
                if lvl in ("error", "fault"):
                    errors.append(entry)
                elif lvl == "warning":
                    warnings.append(entry)

        objects = []
        wires = []
        if isinstance(graph, dict):
            objects = graph.get("objects") or graph.get("Objects") or []
            wires = graph.get("wires") or graph.get("Wires") or []

        if ver == "g1":
            for obj in objects:
                if not isinstance(obj, dict):
                    continue
                msgs = obj.get("messages") or obj.get("Messages") or []
                for m in msgs:
                    if isinstance(m, dict):
                        lvl = str(m.get("level") or m.get("Level") or "").lower()
                        txt = str(m.get("text") or m.get("Message") or m)
                    else:
                        lvl = "error" if "error" in str(m).lower() else "warning"
                        txt = str(m)
                    entry = {
                        "id": obj.get("id") or obj.get("Id"),
                        "name": obj.get("name") or obj.get("Name") or obj.get("nickname") or "",
                        "level": lvl,
                        "message": txt,
                    }
                    if "error" in lvl or "fault" in lvl:
                        errors.append(entry)
                    elif "warn" in lvl:
                        warnings.append(entry)

        solved_ok = True
        if ver == "g2" and isinstance(solve_res, dict) and "Solved" in solve_res:
            solved_ok = bool(solve_res["Solved"])
        ok = solved_ok and len(errors) == 0

        return {
            "ok": ok,
            "version": ver,
            "object_count": len(objects),
            "wire_count": len(wires),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "warnings": warnings,
            "solve_result": solve_res,
            "graph": graph,
        }

    def gh_auto_layout(self, version="g1", col_spacing=240, row_spacing=110, origin_x=80, origin_y=80):
        """Reorganize an existing GH1 or GH2 canvas left-to-right via topological sort."""
        ver = _normalize_version(version)
        graph = self.gh_inspect(version=ver, include_data=False)
        positions = compute_topological_layout(
            graph,
            col_spacing=col_spacing,
            row_spacing=row_spacing,
            origin_x=origin_x,
            origin_y=origin_y,
        )
        if not positions:
            return {"ok": True, "version": ver, "moved_count": 0, "positions": {}}

        if ver == "g1":
            script = """
import json, System, Grasshopper
doc = Grasshopper.Instances.ActiveCanvas.Document
pos_map = {pos!r}
moved = 0
for obj in doc.Objects:
    sid = str(obj.InstanceGuid)
    if sid in pos_map and hasattr(obj, "Attributes") and obj.Attributes is not None:
        xy = pos_map[sid]
        obj.Attributes.Pivot = System.Drawing.PointF(float(xy["x"]), float(xy["y"]))
        obj.Attributes.ExpireLayout()
        moved += 1
Grasshopper.Instances.ActiveCanvas.Refresh()
print(json.dumps({{"moved_count": moved}}))
""".format(pos=positions)
        else:
            script = """
import json, System, Grasshopper2
doc = Grasshopper2.UI.Editor.Instance.Canvas.Document
pos_map = {pos!r}
moved = 0
for sid, xy in pos_map.items():
    obj = doc.Objects.Find(System.Guid(sid))
    if obj is not None and hasattr(obj, "Attributes") and obj.Attributes is not None:
        obj.Attributes.Pivot = System.Drawing.PointF(float(xy["x"]), float(xy["y"]))
        moved += 1
print(json.dumps({{"moved_count": moved}}))
""".format(pos=positions)

        res = self.run_python(script)
        moved_count = 0
        if isinstance(res, dict) and res.get("stdout"):
            try:
                moved_count = int(json.loads(res["stdout"]).get("moved_count", 0))
            except Exception:
                pass
        return {
            "ok": True,
            "version": ver,
            "moved_count": moved_count,
            "positions": positions,
        }


def compute_topological_layout(graph, col_spacing=240, row_spacing=110, origin_x=80, origin_y=80):
    """Compute left-to-right {id: {x, y}} positions via longest-path topological BFS."""
    from collections import deque

    if not isinstance(graph, dict):
        return {}
    objects = graph.get("objects") or graph.get("Objects") or []
    wires = graph.get("wires") or graph.get("Wires") or []
    ids = [str(o.get("id") or o.get("Id")) for o in objects if (o.get("id") or o.get("Id"))]
    if not ids:
        return {}

    id_set = set(ids)
    in_deg = {nid: 0 for nid in ids}
    children = {nid: [] for nid in ids}
    for w in wires:
        src_obj = w.get("from") or w.get("From") or {}
        dst_obj = w.get("to") or w.get("To") or {}
        f_id = str(src_obj.get("id") or src_obj.get("Id") or "")
        t_id = str(dst_obj.get("id") or dst_obj.get("Id") or "")
        if f_id in id_set and t_id in id_set and t_id not in children[f_id]:
            children[f_id].append(t_id)
            in_deg[t_id] += 1

    layer = {nid: 0 for nid in ids if in_deg[nid] == 0}
    queue = deque(nid for nid in ids if in_deg[nid] == 0)
    work_deg = dict(in_deg)
    while queue:
        node = queue.popleft()
        for child in children[node]:
            work_deg[child] -= 1
            layer[child] = max(layer.get(child, 0), layer[node] + 1)
            if work_deg[child] == 0:
                queue.append(child)

    layer_rows = {}
    positions = {}
    for nid in ids:
        col = layer.get(nid, 0)
        row = layer_rows.get(col, 0)
        layer_rows[col] = row + 1
        positions[nid] = {
            "x": int(origin_x + col * int(col_spacing)),
            "y": int(origin_y + row * int(row_spacing)),
        }
    return positions


class GraphBuilder(object):
    """Declarative left-to-right GH1/GH2 graph builder for apply_graph payloads."""

    def __init__(self, version="g1", col_spacing=240, row_spacing=110, origin_x=80, origin_y=80):
        self.version = _normalize_version(version)
        self.col_spacing = int(col_spacing)
        self.row_spacing = int(row_spacing)
        self.origin_x = int(origin_x)
        self.origin_y = int(origin_y)
        self._col_counts = {}
        self._keys = set()
        self.sliders = []
        self.components = []
        self.wires = []

    def _next_xy(self, col, row):
        col_i = int(col)
        if row is None:
            row_i = self._col_counts.get(col_i, 0)
            self._col_counts[col_i] = row_i + 1
        else:
            row_i = int(row)
            self._col_counts[col_i] = max(self._col_counts.get(col_i, 0), row_i + 1)
        x = self.origin_x + col_i * self.col_spacing
        y = self.origin_y + row_i * self.row_spacing
        return x, y

    def _register_key(self, key):
        k = str(key)
        if k in self._keys:
            raise ValueError("Duplicate graph node key: '{}'".format(k))
        self._keys.add(k)
        return k

    def add_slider(
        self,
        key,
        min_val,
        value,
        max_val,
        name=None,
        slider_type=None,
        decimals=None,
        col=0,
        row=None,
    ):
        """Add a parameter slider normalized for GH1 or GH2."""
        k = self._register_key(key)
        x, y = self._next_xy(col, row)
        raw = {
            "key": k,
            "min": min_val,
            "value": value,
            "max": max_val,
            "name": name,
            "x": x,
            "y": y,
        }
        if slider_type is not None:
            raw["type"] = slider_type
        if decimals is not None:
            raw["decimals"] = decimals
        self.sliders.append(normalize_slider(raw, self.version))
        return self

    def add_component(self, key, selector, col=1, row=None):
        """Add a component (preferring proxy Guid as selector)."""
        k = self._register_key(key)
        x, y = self._next_xy(col, row)
        self.components.append({
            "key": k,
            "selector": str(selector),
            "x": x,
            "y": y,
        })
        return self

    def wire(self, src_key, src="", dst_key="", dst="0"):
        """Wire a registered source node output to a destination node input."""
        sk = str(src_key)
        dk = str(dst_key)
        if sk not in self._keys:
            raise KeyError("Unknown source key '{}'.".format(sk))
        if dk not in self._keys:
            raise KeyError("Unknown destination key '{}'.".format(dk))
        self.wires.append({
            "srcKey": sk,
            "src": str(src),
            "dstKey": dk,
            "dst": str(dst),
        })
        return self

    def to_payload(self, solve=True, replace=True, include_deprecated=False):
        """Return complete arguments dictionary ready for g1_apply_graph / g2_apply_graph."""
        return {
            "sliders": list(self.sliders),
            "components": list(self.components),
            "wires": list(self.wires),
            "solve": bool(solve),
            "replace": bool(replace),
            "includeDeprecated": bool(include_deprecated),
        }


def _main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only RhinoMCP + GH1/GH2 diagnostic CLI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=10500)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("context", help="Read get_context from RhinoMCP")
    sub.add_parser("tools", help="List available tools and GH1/GH2 support")

    p_search = sub.add_parser("search", help="Search GH1 or GH2 components")
    p_search.add_argument("version", choices=["g1", "g2"])
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=10)

    p_desc = sub.add_parser("describe", help="Describe a GH1 or GH2 component")
    p_desc.add_argument("version", choices=["g1", "g2"])
    p_desc.add_argument("name")

    p_insp = sub.add_parser("inspect", help="Inspect active GH1 or GH2 canvas graph")
    p_insp.add_argument("version", choices=["g1", "g2"])

    args = parser.parse_args(argv)
    client = RhinoMCPClient(host=args.host, port=args.port)

    if args.cmd == "context":
        out = client.get_context()
    elif args.cmd == "tools":
        out = client.list_tools()
    elif args.cmd == "search":
        out = client.gh_search(args.query, version=args.version, limit=args.limit)
    elif args.cmd == "describe":
        out = client.gh_describe(args.name, version=args.version)
    elif args.cmd == "inspect":
        out = client.gh_inspect(version=args.version)
    else:
        raise RuntimeError("Unknown command: {}".format(args.cmd))

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
