# RhinoCommon 9 Cookbook (Rhino 9 CPython 3 via RhinoMCP)

Practical patterns for running reliable, transactional CAD operations inside Rhino 9 `run_python` (`__rhino_doc__`) and `run_csharp`.

## 1. Document Units & Tolerances

Always read units and tolerances from `__rhino_doc__` at the start of every script instead of assuming millimeters or meters:

```python
import Rhino

doc = __rhino_doc__
units = str(doc.ModelUnitSystem)
tol = doc.ModelAbsoluteTolerance
ang_tol_deg = doc.ModelAngleToleranceDegrees
```

Scale clearances, fillet radii, and mesh offsets relative to `units` and `tol` (for example, `eps = max(tol * 10.0, 1e-4)`).

## 2. Transactional Undo & Atomic Rollback

Wrap every multi-step modeling operation in an Undo record and delete partially added objects if an exception occurs mid-script:

```python
doc = __rhino_doc__
undo_id = doc.BeginUndoRecord("AI: Create Bracket")
created_ids = []
try:
    # Add geometry and append each GUID to created_ids
    pass
except Exception:
    for oid in created_ids:
        doc.Objects.Delete(oid, True)
    raise
finally:
    doc.EndUndoRecord(undo_id)
    doc.Views.Redraw()
```

Using `UndoTransaction(__rhino_doc__, label)` from [scripts/rhino_helpers.py](../scripts/rhino_helpers.py) handles this automatically.

## 3. Semantic `UserString` Tagging & GUID Preservation

Tag every created object on its `ObjectAttributes` so subsequent prompts ("modify level 2 overhang", "regenerate enclosure") can cleanly locate and replace only that group:

- `ai_group`: Logical assembly or task ID (e.g., `"tower_massing"`, `"enclosure_v1"`)
- `ai_part`: Specific component name (e.g., `"core"`, `"top_shell"`, `"boss_flange"`)
- `ai_level`: Architectural datum/floor tag when applicable (e.g., `"L02"`, `"ROOF"`)
- `ai_role`: Functional role (`"mass"`, `"slab"`, `"cutter"`, `"shell"`, `"hardware"`)

Use `replace_tagged_brep()` (`doc.Objects.Replace(guid, new_brep)`) for iterative updates so existing GUIDs remain intact for Grasshopper, material assignments, and BIM links. Call `ensure_layer(__rhino_doc__, ...)` (which auto-applies `DEFAULT_LAYER_COLORS`), pair with `set_layer_material` for clean Shaded/Rendered visual QA, and call `cleanup_empty_default_layers(__rhino_doc__)` to remove unused `Layer 01..05` template clutter.

## 4. CAD Order of Operations

Follow strict solid-modeling sequencing to prevent broken Breps (choose the sequence matching your geometry type):
- **Solid architectural/structural masses (no shelling):** `Primary Solids → Booleans → Fillets/Chamfers`.
- **Shelled industrial enclosures:** `Primary Solid → Shell (Brep.CreateShell) → Concentric Fillets → Through-Cut Booleans`.

Key rules:
1. **Primary Solids First:** Build clean, closed Breps (`Brep.CreateFromBox`, `Extrusion.Create(...).ToBrep()`, `CreateFromLoft`, `CapPlanarHoles(tol)`).
2. **Booleans:** Run `Brep.CreateBooleanUnion`, `Brep.CreateBooleanDifference`, or `Brep.CreateBooleanIntersection` with `__rhino_doc__.ModelAbsoluteTolerance`.
   - Always check `result is not None and len(result) > 0` and verify `b.IsValid` and `b.IsSolid`.
   - Avoid coplanar grazing boolean cutters: extend cutters past the target face by `max(tol * 20.0, 0.5)` in local length units.
3. **Shelling:** Run `Brep.CreateShell(brep, faces_to_remove, thickness, tol)` on clean unfilleted solids before applying exterior/concentric fillets.
4. **Fillets & Chamfers:** Call `brep.Faces.SplitKinkyFaces()` first, then apply `Brep.CreateFilletEdges(brep, edge_indices, start_radii, end_radii, blend_type, rail_type, tol)` in descending radius order.

## 5. Loft, Sweep, Thickening & Join Hygiene

- **Match & Align Profile Curves:** Call `rh.align_loft_curves(curves, closed=...)` before `Brep.CreateFromLoft`. It duplicates curves, enforces consistent open chord/closed winding direction (`crv.Reverse()`), and aligns closed seams (`ChangeClosedCurveSeam`) to prevent loft twisting.
- **Thicken Freeform Surfaces:** Use `rh.thicken_surface_to_solid(surface_brep, thickness, tol, both_sides=False)` (wraps `Brep.CreateOffsetBrep`, joins/caps if needed, and validates `IsValid` + `IsSolid`).
- **Project Outlines & Ray Intersections:** Use `rh.project_brep_outline_xy(brep, tol)` to extract closed XY footprints from organic surfaces/solids, and `rh.safe_ray_shoot(geometries, ray, max_reflections)` for Rhino 9 `RayShootEvent` handling.
- **Close & Join:** For open planar caps, call `brep.CapPlanarHoles(tol)`. When joining multiple faces into a solid, call `Brep.JoinBreps(breps, tol)` and verify `b.IsSolid`.

## 6. Relative Spatial Placement via BoundingBox

Never hardcode world positions when attaching parts to existing geometry. Query `GetBoundingBox(True)` first:

```python
bbox = existing_obj.Geometry.GetBoundingBox(True)
top_center = Rhino.Geometry.Point3d(bbox.Center.X, bbox.Center.Y, bbox.Max.Z)
```

## 7. Loading Bundled Skill Scripts Inside Rhino 9 `run_python`

Rhino 9's embedded RhinoCode CPython 3 runtime does not automatically include plugin directories on `sys.path` and keeps `sys.modules` persistent across script runs. Prepend `scripts/` and **always call `importlib.reload()`** so updates take effect immediately, using `__rhino_doc__` injected by `run_python`:

```python
import importlib
import os
import sys
import Rhino

scripts_dir = os.path.expanduser(
    r"~\.gemini\config\plugins\rhino-mcp-modeling\skills\rhino-mcp-modeling\scripts"
)
if scripts_dir not in sys.path:
    sys.path.insert(0, scripts_dir)

import rhino_helpers as rh
import rhino_validator as rv
import rhino_capture as rc
importlib.reload(rh)
importlib.reload(rv)
importlib.reload(rc)

doc = __rhino_doc__
```

When you need compiled .NET speed or reusable native Rhino 9 commands, invoke `run_csharp` (`__rhino_doc__`) or `manage_plugin_commands`.

## 8. Rhino 9 & CPython 3 (`pythonnet`) Compatibility Rules

- **Use `.Count`, never `len()` on RhinoCommon collections:** `brep.Faces.Count`, `brep.Edges.Count`, `mesh.Vertices.Count` (`BrepFaceList` and similar .NET collections raise `TypeError` with `len()` in CPython 3).
- **Use `rh.safe_ray_shoot()` instead of raw `Intersection.RayShoot()`:** Rhino 9 returns `RayShootEvent` objects (requiring `.Point`).
- **Defaults that bite:**
  - `Transform.Rotation` and `Transform.Scale` without an explicit pivot operate around the **world origin `(0, 0, 0)`**, not the object's bounding-box center.
  - Layer/display colors use integers **`[0..255]`**, whereas PBR material channels use floats **`[0.0..1.0]`**.
  - Validate 2D/3D curves with `rv.audit_curves(doc, gap_tolerance=..., auto_fix=True)` before `Loft`, `Extrude`, or `DWG` export to catch zero-length segments, duplicate curves, and endpoint gaps.
- **Direct HTTP JSON-RPC to Rhino 9 `rhino-mcp`:** Use `RhinoMCPClient` in [scripts/rhino_gh_bridge.py](../scripts/rhino_gh_bridge.py) (which uses `http.client.HTTPConnection("127.0.0.1", port)` with `Host: localhost:<port>`, avoiding `urllib.request` `HTTP 400 Direct IP access is not allowed`).

## 9. Complete Runnable Example

```python
import importlib
import json
import os
import sys
import Rhino

SCRIPTS_DIR = os.path.expanduser(
    r"~\.gemini\config\plugins\rhino-mcp-modeling\skills\rhino-mcp-modeling\scripts"
)
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import rhino_helpers as rh
import rhino_validator as rv
importlib.reload(rh)
importlib.reload(rv)

doc = __rhino_doc__
ctx = rh.get_doc_context(doc)
tol = ctx["tolerance"]

with rh.UndoTransaction(doc, "AI: Stepped Mass with Atrium Cut") as tx:
    rh.cleanup_empty_default_layers(doc)
    rh.delete_tagged_group(doc, "demo_mass")

    outer_box = Rhino.Geometry.Box(
        Rhino.Geometry.Plane.WorldXY,
        Rhino.Geometry.Interval(0.0, 24.0),
        Rhino.Geometry.Interval(0.0, 16.0),
        Rhino.Geometry.Interval(0.0, 12.0),
    ).ToBrep()

    # Extend cutter vertically past Z=0 and Z=12 to avoid coplanar Boolean grazing
    pad = max(tol * 20.0, 0.5)
    atrium_cutter = Rhino.Geometry.Box(
        Rhino.Geometry.Plane.WorldXY,
        Rhino.Geometry.Interval(8.0, 16.0),
        Rhino.Geometry.Interval(5.0, 11.0),
        Rhino.Geometry.Interval(-pad, 12.0 + pad),
    ).ToBrep()

    results, diag = rh.safe_boolean_difference([outer_box], [atrium_cutter], tol)
    if not diag["ok"]:
        raise RuntimeError("Boolean difference failed: {}".format(diag))

    created_ids = []
    for idx, brep in enumerate(results):
        oid = rh.add_tagged_brep(
            doc,
            brep,
            layer_path="ARCH::01_Massing",
            group="demo_mass",
            part="main_volume_{}".format(idx),
            level="ALL",
            role="mass",
            tx=tx,
        )
        created_ids.append(oid)

audit = rv.audit_objects(doc, obj_ids=created_ids)
print(json.dumps({"context": ctx, "boolean": diag, "audit": audit}, indent=2))
```
