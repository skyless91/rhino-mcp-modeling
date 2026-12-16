---
name: rhino-mcp-modeling
description: Use when creating, editing, inspecting, or analyzing 3D geometry or parametric Grasshopper 1/2 graphs in Rhino 9 via RhinoMCP for architectural modeling, industrial design, massing, NURBS/SubD surfaces, or CAD verification.
---

# Rhino 9 MCP Modeling & Grasshopper (v2.1)

**Author:** Alonso Gordillo Díaz | **Version:** 2.1.0 | **Last updated:** 2026-12-16

Never model blind in Rhino 9. Treat Rhino 9 as a stateful CAD kernel requiring grounded units, transactional edits, automated geometric auditing, and visual verification.

## When to Use

- **Use for:** Any Rhino 9 `rhino-mcp` modeling, Grasshopper 1 (`g1_*`) / Grasshopper 2 (`g2_*`) parametric graphs, architectural massing/analysis, NURBS/SubD surfacing, or DFM verification.
- **Do NOT use for:** Non-Rhino 3D engines (Blender, Sculta) or standalone external `.gha` C# plugin compilation without an active Rhino 9 MCP session.

## Mandatory Execution Contract

1. **Ground in Document State:** Call `get_context` (or `get_doc_context(__rhino_doc__)` via `run_python`) to read `ModelUnitSystem`, `ModelAbsoluteTolerance`, layers, selection, and Grasshopper canvas state first.
2. **Structure Layers & Tags:** Create hierarchical layers (`ensure_layer(__rhino_doc__, ...)`), apply materials (`set_layer_material`), clean unused default layers (`cleanup_empty_default_layers(__rhino_doc__)`), and tag every object with `UserString` keys (`ai_group`, `ai_part`, `ai_level`, `ai_role`). Preserve GUIDs on edits via `replace_tagged_brep()`.
3. **Build Transactionally:** Use `run_python` (`__rhino_doc__` inside `UndoTransaction`) or `run_csharp` for RhinoCommon 9 Breps, Booleans, lofts, shells, and fillets; use `rhino_gh_bridge.py` (`GraphBuilder`) for `g1_*`/`g2_*` graphs; use `manage_plugin_commands` when creating reusable Rhino 9 commands.
4. **Validate Geometry:** Audit created/modified objects via [scripts/rhino_validator.py](./scripts/rhino_validator.py) (`audit_objects`, `check_clashes`, `measure_min_clearance`) and `gh_audit()` for Grasshopper. Fix open or invalid Breps before continuing.
5. **Visual QA:** Call `get_viewport_image` (`set_camera` / `zoom_to_object` / `zoom_to_layer`) or [scripts/rhino_capture.py](./scripts/rhino_capture.py) (`iso_sw`, `eye_level`, `("Shaded", "X-Ray")`) for isometric + orthographic views. Inspect images for scale, alignment, and collisions.
6. **Save & Report Verified Output:** Save via `save_doc` when requested and report units, layers, object IDs/counts, audit pass/fail metrics, and architectural, DFM, or Grasshopper results.

## Discipline Routing (Read Only What Applies)

- **Core RhinoCommon 9 / Breps / Booleans / Fillets / Undo:** [references/rhinocommon-cookbook.md](./references/rhinocommon-cookbook.md) + [scripts/rhino_helpers.py](./scripts/rhino_helpers.py)
- **Architecture (levels, GFA/COS/FAR, orientation, Make2D):** [references/architecture-workflows.md](./references/architecture-workflows.md) + [scripts/rhino_analyzers.py](./scripts/rhino_analyzers.py)
- **Industrial Design & DFM (surfaces, shelling, draft, thickness, STEP/STL):** [references/industrial-design-dfm.md](./references/industrial-design-dfm.md) + [scripts/rhino_analyzers.py](./scripts/rhino_analyzers.py)
- **Parametric Grasshopper 1 & 2 (`g1_*` / `g2_*`, sliders, graphs, diagnostics):** [references/grasshopper-workflows.md](./references/grasshopper-workflows.md) + [scripts/rhino_gh_bridge.py](./scripts/rhino_gh_bridge.py)

## Tool Selection Quick Reference

| Task | Rhino 9 Tool / Script |
| :--- | :--- |
| Scene state, units, GH status | `get_context` + `run_python` (`get_doc_context(__rhino_doc__)`) |
| Layer hierarchy & materials | `ensure_layer()` + `set_layer_material` |
| Object query / selection / commands | `list_objects` / `set_selection` / `run_command` / `manage_plugin_commands` |
| Complex Breps, NURBS & Booleans | `run_python` (`__rhino_doc__`) / `run_csharp` + `rhino_helpers.py` |
| Parametric Grasshopper (GH1 & GH2) | `rhino_gh_bridge.py` (`GraphBuilder`, `gh_apply_builder`, `extract_placed_map`, `gh_audit`, `gh_set_preview`) / `g1_*` & `g2_*` |
| Solid, clash & clearance audit | `rhino_validator.py` (`audit_objects`, `check_clashes`, `measure_min_clearance`) |
| GFA, COS/FAR, draft, thickness | `rhino_analyzers.py` (`analyze_massing`, `analyze_draft_angles`, `analyze_wall_thickness`) |
| Visual inspection & framing | `get_viewport_image` / `set_camera` / `zoom_to_object` / `rhino_capture.py` |

## Verification Red Flags

| Rationalization | Required Action |
| :--- | :--- |
| "Simple box/extrusion, skip audit." | Uncapped extrusions break downstream Booleans. Always audit. |
| "Boolean didn't throw, so it's solid." | Booleans can return open Breps. Check `is_solid` and `naked_edge_count == 0`. |
| "Assume mm or meters." | Scale errors ruin CAD models. Read `ModelUnitSystem` first. |
| "Math is exact, skip capture." | Inverted Z or twisted lofts pass math checks. Always inspect captures. |
| "Put objects on Default layer." | Pollutes user scenes. Use hierarchical layers and `UserString` tags. |

## Common Mistakes

- **Mixing `rhinoscriptsyntax` GUIDs with `Rhino.Geometry`:** Stay in `Rhino.Geometry` + `__rhino_doc__.Objects` inside `run_python`.
- **Filleting before Booleans/Shell:** Shell enclosures before fillets/cutouts (`Primary Solid → Shell → Fillets → Cutouts`); for non-shelled solids, fillet last, calling `SplitKinkyFaces()` first.
- **Unaligned closed loft seams:** Use `align_loft_curves()` to match directions and call `ChangeClosedCurveSeam`.
- **Stale module cache in RhinoCode:** Always call `importlib.reload()` after importing bundled skill modules.
- **Rhino 9 / `pythonnet` traps:** Use `.Count` (never `len()`) on RhinoCommon collections and `safe_ray_shoot()` instead of raw `Intersection.RayShoot()`.
- **Guessing Grasshopper names or slider schemas:** Resolve proxy GUIDs via `search`/`describe` first; GH1 sliders require `type`, GH2 sliders require `decimals` (handled automatically by `GraphBuilder`).
- **Hardcoded world coordinates / stray curves:** Query `GetBoundingBox(True)` for relative placement and keep helper curves in memory.
