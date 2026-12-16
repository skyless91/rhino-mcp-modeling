# Grasshopper 1 & 2 Parametric Workflows (Rhino 9 MCP)

Use this guide when authoring, auditing, or baking parametric **Grasshopper 1 (`g1_*`)** or **Grasshopper 2 (`g2_*`)** graphs through Rhino 9 `rhino-mcp` and [scripts/rhino_gh_bridge.py](../scripts/rhino_gh_bridge.py).

## 1. Choosing the Right Engine

| Goal | Recommended Path |
| :--- | :--- |
| One-off explicit solids, Booleans, DFM shells, exact tagging | Direct RhinoCommon (`run_python` + `rhino_helpers.py`) |
| Live sliders, parametric facades, structural grids, broad GH ecosystem | **Grasshopper 1 (`g1_*`)** via `RhinoMCPClient` + `GraphBuilder` |
| Next-gen GH2 dataflow, fast multi-threaded diagnostics, modern components | **Grasshopper 2 (`g2_*`)** via `RhinoMCPClient` + `GraphBuilder` |
| Parametric exploration + production CAD deliverables | **Hybrid:** Generate in GH1/GH2 → Bake to `ARCH::*` / `ID::*` with `UserString` tags → Audit with `rhino_validator.py` / `rhino_analyzers.py` |

## 2. GH1 vs. GH2 Exact API Parity & Differences

| Capability | Grasshopper 1 (`version="g1"`) | Grasshopper 2 (`version="g2"`) |
| :--- | :--- | :--- |
| Start engine | `g1_start` | `g2_start` |
| Search / Describe | `g1_search_components` / `g1_describe_component` | `g2_search_components` / `g2_describe_component` |
| Batch place & wire | `g1_apply_graph` | `g2_apply_graph` |
| **Slider schema** | **`type`**: `"float" \| "int" \| "even" \| "odd"` | **`decimals`**: integer `0..12` (`0` = integer) |
| Solve canvas | `g1_solve_graph(zoom_views=...)` | `g2_solve_canvas()` → `{Solved, Errors, Warnings, Diagnostics[]}` |
| Read graph & data | `g1_get_canvas_graph(include_data, sample_size)` | `g2_get_canvas_graph(include_data, sample_size)` |
| Clear canvas | `g1_clear_canvas(confirm=True)` | `g2_clear_canvas(confirm=True)` |

`GraphBuilder` and `RhinoMCPClient.gh_apply_graph()` automatically translate slider schemas (`type` ↔ `decimals`) so one script works across both engines.

## 3. Mandatory 6-Step Grasshopper Contract

1. **Check Context & Start Only Target Engine:** Call `client.get_context()` first. Call `client.gh_start(version)` only if that canvas is not already open (`canvasOpen == False`).
2. **Search & Describe Before Placing:** Run `client.gh_search(query, version=...)` and `client.gh_describe(name, version=...)` to lock exact **proxy GUIDs** (`selector`) and exact input/output port identifiers before wiring. Never guess component names or port nicknames.
3. **Build Left-to-Right with `GraphBuilder`:** Organize nodes into clean columns (`col=0` sliders, `col=1..N` geometry ops, final column outputs) and push the whole graph in one round-trip via `client.gh_apply_builder(gb)`. Use `extract_placed_map(apply_res)` to parse the `{"placed": [{"key", "id", "kind"}]}` response into a `{key: guid}` map.
4. **Solve & Audit (`gh_audit`):** Call `client.gh_audit(version=...)`. Confirm `ok == True`, `error_count == 0`, and check volatile data branches in `graph` so no component silently outputs `<empty>`.
5. **Visual QA:** Capture Rhino's live GH preview via `client.get_viewport_image(...)` (or `rhino_capture.py`) across perspective and orthographic views.
6. **Optional Hybrid Bake & CAD Validation:** When the user needs real Rhino `.3dm` geometry or STEP/area reports, bake output Breps onto hierarchical `ARCH::*` / `ID::*` layers tagged with `UserString` keys, hide the GH overlay via `client.gh_set_preview(version=..., enabled=False)`, and run `rhino_validator.py` + `rhino_analyzers.py`.

## 4. Rhino 9 CPython 3 / .NET Interop Tips (GH1 & GH2)

- **GH1 `System.Decimal` sliders:** When reading a GH1 `GH_NumberSlider` inside Rhino 9 Python 3 (`run_python`), cast via `float(str(obj.Slider.Value))` to avoid `TypeError` on `.NET System.Decimal`.
- **GH2 numeric constants without extra sliders:** Set persistent numeric inputs on `Grasshopper2.UI.Editor.Instance.Canvas.Document` objects using `o.Set(System.Array[System.Double]([val]))` followed by `o.Expire()`.
- **Post-bake preview hygiene:** Always call `client.gh_set_preview(version=..., enabled=False)` after baking so Rhino QA captures show clean baked solids without red GH wireframe overlays.

## 5. Common Grasshopper Pitfalls

- **Ambiguous component names:** Multiple components share names (e.g., `Move`, `Circle`, `Construct Point`). Always pass the **proxy `Guid`** returned by `gh_search()` as `selector`.
- **Slider schema mismatch:** Passing `decimals` to `g1_apply_graph` or `type` to `g2_apply_graph` fails validation—use `GraphBuilder` or `normalize_slider()`.
- **Non-empty `src` on pure parameters:** When wiring from a Number Slider or pure Geometry param, pass `src=""` or `src="0"`.
- **Accidental wire stacking:** Both `apply_graph` and `connect_many` replace existing destination wires by default (`replace=True`); keep `replace=True` when updating graphs so stale wires don't accumulate.
- **Destructive `clear_canvas` guard:** `g1_clear_canvas` and `g2_clear_canvas` do nothing unless `confirm=True` is explicitly passed.
- **Messy existing `.gh` canvases:** Call `client.gh_auto_layout(version="g1"|"g2")` to automatically reorganize existing nodes left-to-right via topological sort.

## 5. Verified GH1 ↔ GH2 Component Equivalences (Rhino 9)

| Concept | Grasshopper 1 (`g1_*`) | Grasshopper 2 (`g2_*`) |
| :--- | :--- | :--- |
| Domain / Interval | `Construct Domain` (`Maths/Domain`) | `Interval From Limits` (`Vector/Interval`) |
| Numeric Sequence | `Range` (`D`, `N` = steps) | `Range From Limits` (`Start`, `End`, `Steps` = `N-1`) |
| Angle Input | `Radians` (`Degrees` → `Radians`) | `Angle Degrees` (`Degrees` → `Angle`) |
| Point from XYZ | `Construct Point` (`X`, `Y`, `Z`) | `Point XYZ` (`x`, `y`, `z`) |
| Base Plane | `XY Plane` (`Origin`) | `World XY` (`Origin`) |
| Plane Rotation | `Rotate Plane` (`Plane`, `Angle`) | `Rotate Plane` (`Plane`, `Angle`) |
| Parametric Box | `Domain Box` (`Base`, `X`, `Y`, `Z`) | `Box From Intervals` (`Pl`, `Xi`, `Yi`, `Zi`) |
| Constant Value | `Panel` (`UserText`) | `Number` (`o.Set(System.Array[System.Double]([val]))`) |

## 6. Complete Runnable Example (Dual GH1 / GH2)

Switching `VERSION = "g1"` to `VERSION = "g2"` builds, wires, solves, and audits the same parametric cylinder grid in either engine:

```python
import json
import os
import sys

SCRIPTS_DIR = os.path.expanduser(
    r"~\.gemini\config\plugins\rhino-mcp-modeling\skills\rhino-mcp-modeling\scripts"
)
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from rhino_gh_bridge import GraphBuilder, RhinoMCPClient, extract_placed_map

VERSION = "g1"  # Change to "g2" for Grasshopper 2
client = RhinoMCPClient(port=10500)
client.gh_start(version=VERSION)
client.gh_clear(version=VERSION, confirm=True, solve=False)

# 1. Resolve exact proxy GUIDs instead of guessing names
pt_info = client.gh_search("Construct Point", version=VERSION, limit=3)
cyl_info = client.gh_search("Cylinder", version=VERSION, limit=5)
# Pick exact proxy Guid from search results (inspect via gh_describe first if unsure)
pt_guid = pt_info[0]["guid"] if isinstance(pt_info, list) else pt_info["matches"][0]["guid"]
cyl_guid = cyl_info[0]["guid"] if isinstance(cyl_info, list) else cyl_info["matches"][0]["guid"]

# 2. Build clean left-to-right parametric graph
gb = GraphBuilder(version=VERSION)
gb.add_slider("x_coord", -10.0, 0.0, 10.0, name="X", slider_type="float", decimals=2, col=0)
gb.add_slider("y_coord", -10.0, 0.0, 10.0, name="Y", slider_type="float", decimals=2, col=0)
gb.add_slider("radius", 0.5, 2.5, 8.0, name="Radius", slider_type="float", decimals=2, col=0)
gb.add_slider("height", 1.0, 6.0, 20.0, name="Height", slider_type="float", decimals=2, col=0)

gb.add_component("base_pt", pt_guid, col=1)
gb.add_component("cyl", cyl_guid, col=2)

gb.wire("x_coord", "", "base_pt", "0")
gb.wire("y_coord", "", "base_pt", "1")
gb.wire("base_pt", "0", "cyl", "0")
gb.wire("radius", "", "cyl", "1")
gb.wire("height", "", "cyl", "2")

# 3. Apply via builder, map placed GUIDs, solve, and audit
apply_res = client.gh_apply_builder(gb, solve=True, replace=True)
placed_map = extract_placed_map(apply_res)
audit = client.gh_audit(version=VERSION, include_data=True, sample_size=3)

print(json.dumps({"placed": placed_map, "audit_ok": audit["ok"], "errors": audit["errors"]}, indent=2))
```
