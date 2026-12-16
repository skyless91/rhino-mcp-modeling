# Industrial Design & DFM Playbook

Use this guide for product enclosures, ergonomic housings, consumer hardware, NURBS/SubD surfacing, and Design for Manufacturing (DFM) checks in Rhino via RhinoMCP.

## 1. Standard Layer Hierarchy

- `ID::00_Reference` — Construction planes, bounding envelopes, ergonomic clearance mannequins, PCB/battery keep-outs.
- `ID::01_Primary_Surfaces` — Master A-surfaces (outer styling surfaces before thickening/joining).
- `ID::02_Solids` — Closed watertight Brep bodies (upper housing, lower housing, buttons).
- `ID::03_Internal_Features` — Shell walls, ribs, screw bosses, snap-fits, lip-and-groove joints.
- `ID::04_Hardware` — Fasteners, heat-set inserts, O-rings, ports.
- `ID::99_DFM_Analysis` — Parting planes, draft/thickness check overlays.

Use `ensure_layer()` with Rhino 9 `set_layer_material` to visually distinguish outer housings from internal hardware keep-outs during QA captures.

## 2. Clean NURBS & SubD Surfacing Discipline

- **Guide Curves First:** Use clean, single-span or low-control-point degree 3–5 curves. Avoid dense control-point polylines that create rippled surfaces.
- **Continuity:**
  - `G0` (positional) for crisp chamfers and intentional parting lines.
  - `G1` (tangent) for standard consumer fillets and blends.
  - `G2` (curvature) for primary Class-A industrial surfaces where highlight reflections matter.
- **Avoid Degenerate Poles:** When lofting or sweeping to a point, inspect surface normals and curvature; prefer trimmed four-sided patches over collapsed triangular poles where possible.
- **Thickening & Shelling:**
  - Validate the outer solid (`IsSolid == True`) before shelling.
  - Use `Brep.CreateShell(brep, open_faces, wall_thickness, tol)`. Note inward vs. outward sign: positive/negative thickness depends on face normal orientation—always verify the resulting `BoundingBox` and volume against intent.
- **Validated Enclosure Order of Operations:**
  - Follow **`Primary Solid (with outer draft) → Shell (Brep.CreateShell) → Concentric Fillets (R_int = max(R_ext - wall, R_min)) → Through-Cut Booleans (screen/port cutouts)`**. Applying fillets before `CreateShell` often fragments faces and fails shelling.
  - Always call `brep.Faces.SplitKinkyFaces()` before `Brep.CreateFilletEdges` on extruded/drafted solids.
- **Molding & Internal Structural Rules of Thumb:**
  - Nominal wall thickness (injection-molded ABS/PC): typically `1.8 mm`–`3.0 mm`.
  - Rib thickness at base: `50%`–`60%` of nominal wall thickness to avoid sink marks.
  - Apply `2°–3°` draft to top-cutout cutters (e.g., screen openings) so cutout walls release cleanly; fillet internal corners of ports (e.g., USB-C) to reduce stress risers.
  - Explicitly flag side-wall cutouts (e.g., USB-C on `-Y`) as requiring a mold side-action slider.
  - Apply fillets and chamfers ordered from largest radius to smallest radius.

## 3. DFM Verification Workflow

Run [scripts/rhino_validator.py](../scripts/rhino_validator.py) and [scripts/rhino_analyzers.py](../scripts/rhino_analyzers.py) before signing off any product part:

1. **Watertightness & STEP Dry-Run (`check_export_readiness`):**
   - `is_valid == True`, `is_solid == True`, `naked_edge_count == 0`, `non_manifold_edge_count == 0`, `volume > 0`.
   - Pass `verify_step_write=True` for a real Rhino `FileStp.Write` dry-run against a temporary `.stp` file.
2. **Draft Angle Analysis (`analyze_draft_angles`):**
   - Specify the mold pull axis (`pull_vector=(0, 0, 1)` for standard top/bottom split).
   - Use `bidirectional=True` on shelled housings to separate `+Z` cavity draft from `-Z` core draft without false undercuts, or `bidirectional=False` for outer-cavity-only checks; pass `side_action_vectors` (e.g. `[(0, -1, 0)]`) for side-slider cutouts.
   - Default minimum draft target: `>= 2.0 deg` (`1.0 deg` minimum for polished un-textured walls; `>= 3.0 deg` for textured surfaces).
3. **Wall Thickness Check (`analyze_wall_thickness`):**
   - Cast inward rays across sampled surface points (`Intersection.MeshRay`) with opposing-normal filtering so corner/cutout grazing hits are separated from real wall thickness.
   - Verify `min_measured`, `p05_measured`, and `p10_measured` respect the manufacturing minimum (e.g., `>= 1.2 mm` injection molding, `>= 1.0 mm`–`1.5 mm` FDM/SLA).
4. **Assembly Clearances & Clash Check (`measure_min_clearance` / `check_clashes`):**
   - Run `measure_min_clearance(__rhino_doc__, housing_ids, hardware_ids, min_required=...)` between mating housings and internal PCB/hardware keep-out boxes:
     - FDM 3D printing: `0.20 mm`–`0.30 mm` radial clearance
     - SLA / CNC machining: `0.10 mm`–`0.15 mm` radial clearance
     - PCB keep-outs: verify prompt target (e.g., `>= 1.5 mm`) with zero clashes.

## 4. Export Readiness Checklist

- **STEP (`.stp`/`.step`) for CNC / Injection Molding:** Keep geometry as analytic NURBS Breps (`IsSolid == True`), confirm document units (`Millimeters`), verify zero naked edges, and pick the appropriate STEP schema (`AP203`, `AP214`, or `AP242`).
- **STL / 3MF for 3D Printing:** Confirm watertight closed solid (`naked_edge_count == 0`), confirm scale in `Millimeters`, and generate preview mesh with fine chord tolerance (`0.01 mm`–`0.05 mm`) to verify no faceted curves or self-intersections.
- **Visualization Mesh Formats (`.obj`, `.glb`, `.gltf`):** Remember `.obj` exports convert Rhino `Z-up` to `Y-up`, `.glb` embeds textures in a single binary, and `.gltf` writes external texture files.
