# Rhino 9 MCP Modeling & Grasshopper Rules

When the user asks for Rhino 9 CAD modeling, RhinoCommon 9 scripting, Grasshopper 1/2 (`g1_*`/`g2_*`) graphs, or architectural/DFM analysis via RhinoMCP:

1. Load and follow the `rhino-mcp-modeling` skill before writing Rhino scripts or building Grasshopper graphs.
2. Always ground document units and tolerances (`get_context` + `get_doc_context(__rhino_doc__)`) before creating geometry.
3. Wrap modeling edits in `UndoTransaction`, organize into `ARCH::*` / `ID::*` layers with `UserString` tags, preserve GUIDs via `replace_tagged_brep()`, and call `importlib.reload()` after importing bundled skill modules inside RhinoCode.
4. For Grasshopper 1 & 2, resolve exact proxy GUIDs via `search`/`describe` before wiring and use `GraphBuilder` + `gh_apply_builder()` + `gh_audit()`.
5. Audit solid integrity (`audit_objects`, `check_clashes`, `measure_min_clearance`) and visually inspect multi-view captures (`get_viewport_image` or `rhino_capture.py`) before finalizing deliverables.
