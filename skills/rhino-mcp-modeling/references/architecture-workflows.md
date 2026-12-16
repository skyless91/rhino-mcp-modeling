# Architecture Workflows & Analysis Playbook

Use this guide for architectural massing, building layouts, programmatic stacking, quantitative area/envelope analysis, and 2D drawing preparation in Rhino via RhinoMCP.

## 1. Standard Layer Hierarchy

Always organize architectural geometry under clean parent/child layers before adding objects:

- `ARCH::00_Site` — Property boundary, setbacks, terrain/topography, context buildings, North arrow.
- `ARCH::01_Massing` — Conceptual building volumes and program blocks (closed solids).
- `ARCH::02_Structure` — Columns, beams, shear walls, structural cores.
- `ARCH::03_Envelope` — Facade glazing, solid cladding, louvers, roof assemblies.
- `ARCH::04_Floors` — Floor plates / slabs tagged by level (`ai_level`).
- `ARCH::05_Cores` — Vertical circulation (stairs, elevators, shafts).
- `ARCH::99_Analysis` — Contour floor slices, solar/orientation diagrams, clash markers.

Use `ensure_layer()` (which auto-applies `DEFAULT_LAYER_COLORS`), pair with Rhino 9 `set_layer_material` for clear Shaded/Rendered QA captures, and call `cleanup_empty_default_layers(__rhino_doc__)` to strip unused `Layer 01..05` template layers. On iterative massing updates, prefer `replace_tagged_brep()` to preserve object GUIDs.

## 2. Datum & Level Discipline

- Establish an explicit datum table before modeling:
  - Ground elevation (`Z = 0.0` unless site survey specifies datum).
  - Floor-to-floor heights (e.g., Lobby `4.5 m`, Typical `3.6 m`, Mechanical `4.2 m`).
  - Slab thickness (e.g., `0.25 m`–`0.35 m`) and clear ceiling height check.
- Tag every level-specific object with `ai_level="L01"`, `"L02"`, etc., and `ai_role="mass" | "slab" | "core" | "envelope"`.
- Verify document units (`Meters`, `Feet`, `Millimeters`) via `get_doc_context()` before setting heights.

## 3. Quantitative Massing & Feasibility Analysis

Use `analyze_massing()` and `slice_floor_plates()` in [scripts/rhino_analyzers.py](../scripts/rhino_analyzers.py) to report real CAD-measured metrics rather than estimating:

1. **Gross Floor Area (GFA):** Slice closed massing volumes horizontally at each floor elevation (`Brep.CreateContourCurves` + `Brep.CreatePlanarBreps`) to compute exact per-level and total area.
2. **Site Coverage (COS) & Floor Area Ratio (FAR / CUS):**
   - `COS = footprint_area / site_area`
   - `FAR = total_gfa / site_area`
   - Measure `footprint_area` at ground/podium datum or from planar union of projected level footprints.
3. **Envelope & Compactness:**
   - Total exterior surface area (`envelope_area`)
   - Surface-to-Volume ratio (`envelope_area / volume`) as an early thermal/cost compactness indicator.
4. **Facade Orientation Breakdown:**
   - Classify exterior Brep faces against the project `north_vector` (default `(0, 1, 0)`):
     - `roof` (`normal.Z > 0.7`)
     - `underside` (`normal.Z < -0.7`, e.g., cantilevers/soffits)
     - `north`, `east`, `south`, `west` (by horizontal normal azimuth quadrants)
   - Report square area and percentage per orientation to inform shading, WWR (window-to-wall ratio), and daylighting decisions.

## 4. Clash & Clear-Height Checks

- Run `check_clashes(__rhino_doc__, structure_ids, core_ids)` and `measure_min_clearance()` from [scripts/rhino_validator.py](../scripts/rhino_validator.py) to flag unintended solid intersections and verify structural clearances or stair/ramp headroom.
- Avoid coplanar z-fighting in `Shaded` views between vertical cores and roof/podium slabs: either Boolean-subtract cores from slabs when volumetric separation is desired, or offset/trim cleanly without coplanar overlapping faces.
- Verify cantilevers, podium clearances, and stair/ramp headroom directly from `GetBoundingBox(True)` Z-intervals rather than visual guesses.

## 5. Sectioning & `Make2D` Drawing Preparation

Before running `Make2D` or exporting 2D vector drawings:
1. Hide `ARCH::99_Analysis` and any temporary cutters.
2. Confirm all 3D masses are closed and free of duplicate coincident faces.
3. Generate clean horizontal floor contours with `slice_floor_plates()` or vertical section curves with `Brep.CreateContourCurves(brep, start_pt, end_pt, interval)`.
4. Switch to the target named view (`Top`, `Front`, `Right`, or isometric) before invoking `Make2D`, keep resulting 2D curves on a dedicated `ARCH::2D_Drawings::<ViewName>` layer, and run `rv.audit_curves(__rhino_doc__, layer_prefix="ARCH::2D_Drawings")` before exporting `.dwg`/`.dxf` (AutoCAD `2004`–`2018`).

## 6. Organic NURBS / Freeform Structures & Canopies

- **Loft & Thickening:** Align section curves with `align_loft_curves()` before `Brep.CreateFromLoft`, then solidify double-curved surfaces via `thicken_surface_to_solid(srf_brep, thickness, tol)`. Note that normal offsetting expands the exterior bounding box slightly along sloped perimeter edges—compensate profile bounds if exact outer footprint dimensions are required.
- **Organic Base Slabs:** Extract the canopy perimeter via `project_brep_outline_xy(srf_brep, tol)` and offset outward (`Curve.Offset`) by the target overhang before extruding and capping.
- **Inclined Columns Supporting Freeform Roofs:** Trim **both** ends cleanly—make a flat horizontal Boolean plane cut at `Z = base_z` (preventing millimeter-scale sub-slab protrusion from tilted cylinder caps) and Boolean-trim the top against the canopy solid using `safe_ray_shoot()` to aim past the underside without reaching the top surface. Audit zero overlap (`0.0 m³`) and positive clearance below the upper roof surface.
- **Multi-Mode Visual QA:** Inspect both `Shaded` (`iso`, `iso_sw`, `eye_level`, `top`, `front`, `right`) and `X-Ray` views via `capture_views(..., display_mode=("Shaded", "X-Ray"))` to verify column seating inside the canopy intrados.
