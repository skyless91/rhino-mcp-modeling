# -*- coding: utf-8 -*-
"""Architectural and Industrial Design / DFM analyzers for Rhino 9 MCP.

Targeted natively at Rhino 9 (CPython 3 / RhinoCommon 9 / RhinoMCP).
"""

import math
import os
import tempfile

try:
    import Rhino
    import System
    import scriptcontext as sc
except ImportError:
    Rhino = None
    System = None
    sc = None


def _resolve_doc(doc=None):
    if doc is not None:
        return doc
    if Rhino is not None and Rhino.RhinoDoc.ActiveDoc is not None:
        return Rhino.RhinoDoc.ActiveDoc
    if sc is not None and sc.doc is not None:
        return sc.doc
    raise RuntimeError("No active Rhino 9 document available.")


def _coerce_guid(obj_id):
    if isinstance(obj_id, System.Guid):
        return obj_id
    return System.Guid(str(obj_id))


def _to_brep(geom):
    if isinstance(geom, Rhino.Geometry.Brep):
        return geom
    if isinstance(geom, Rhino.Geometry.Extrusion):
        return geom.ToBrep()
    if isinstance(geom, Rhino.Geometry.SubD):
        return geom.ToBrep()
    return None


def _collect_breps(doc, obj_ids=None, group=None):
    breps = []
    ids = []
    if obj_ids is not None:
        for raw_id in obj_ids:
            obj = doc.Objects.FindId(_coerce_guid(raw_id))
            if obj is None or obj.IsDeleted or obj.Geometry is None:
                continue
            b = _to_brep(obj.Geometry)
            if b is not None:
                breps.append(b)
                ids.append(str(obj.Id))
    else:
        for obj in doc.Objects:
            if obj is None or obj.IsDeleted or obj.Geometry is None:
                continue
            if group is not None and obj.Attributes.GetUserString("ai_group") != str(group):
                continue
            b = _to_brep(obj.Geometry)
            if b is not None:
                breps.append(b)
                ids.append(str(obj.Id))
    return breps, ids


def _brep_to_joined_mesh(brep):
    meshes = Rhino.Geometry.Mesh.CreateFromBrep(brep, Rhino.Geometry.MeshingParameters.Default)
    if not meshes:
        return None
    joined = Rhino.Geometry.Mesh()
    for m in meshes:
        joined.Append(m)
    joined.Faces.ConvertQuadsToTriangles()
    joined.Normals.ComputeNormals()
    joined.FaceNormals.ComputeFaceNormals()
    return joined


def _triangle_area(p0, p1, p2):
    v1 = p1 - p0
    v2 = p2 - p0
    return 0.5 * Rhino.Geometry.Vector3d.CrossProduct(v1, v2).Length


def slice_floor_plates(doc, obj_ids, floor_to_floor, base_z=None, top_z=None):
    """Slice Breps horizontally at floor elevations and compute per-level area."""
    doc = _resolve_doc(doc)
    tol = float(doc.ModelAbsoluteTolerance)
    step = float(floor_to_floor)
    if step <= 0.0:
        raise ValueError("floor_to_floor must be positive.")

    breps, _ = _collect_breps(doc, obj_ids=obj_ids)
    if not breps:
        return {"levels": [], "total_gfa": 0.0, "footprint_area": 0.0}

    union_bb = Rhino.Geometry.BoundingBox.Empty
    for b in breps:
        union_bb.Union(b.GetBoundingBox(True))

    z_min = float(base_z) if base_z is not None else float(union_bb.Min.Z)
    z_max = float(top_z) if top_z is not None else float(union_bb.Max.Z)
    # Offset slice slightly above slab bottom so ground floor cleanly intersects solid
    slice_offset = min(step * 0.05, max(tol * 20.0, 0.05))

    levels = []
    idx = 0
    z_curr = z_min
    while z_curr < z_max - tol * 10.0:
        z_plane = z_curr + slice_offset
        if z_plane >= z_max:
            break
        plane = Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(0.0, 0.0, z_plane),
            Rhino.Geometry.Vector3d.ZAxis,
        )
        level_area = 0.0
        for b in breps:
            bb = b.GetBoundingBox(True)
            if z_plane < bb.Min.Z - tol or z_plane > bb.Max.Z + tol:
                continue
            res = Rhino.Geometry.Intersect.Intersection.BrepPlane(b, plane, tol)
            ok = res[0]
            curves = res[1]
            if not ok or not curves:
                continue
            closed_curves = [c for c in curves if c is not None and c.IsClosed]
            if not closed_curves:
                continue
            planar = Rhino.Geometry.Brep.CreatePlanarBreps(closed_curves, tol)
            if planar:
                for p in planar:
                    amp = Rhino.Geometry.AreaMassProperties.Compute(p)
                    if amp is not None:
                        level_area += float(amp.Area)

        levels.append({
            "level": "L{:02d}".format(idx + 1),
            "elevation": round(z_curr, 4),
            "area": round(level_area, 4),
        })
        idx += 1
        z_curr += step

    total_gfa = sum(item["area"] for item in levels)
    footprint = levels[0]["area"] if levels else 0.0
    return {
        "levels": levels,
        "level_count": len(levels),
        "total_gfa": round(total_gfa, 4),
        "footprint_area": round(footprint, 4),
    }


def _classify_normal(normal, north_vec, east_vec):
    if normal.Z > 0.7:
        return "roof"
    if normal.Z < -0.7:
        return "underside"
    horiz = Rhino.Geometry.Vector3d(normal.X, normal.Y, 0.0)
    if not horiz.Unitize():
        return "roof"
    n_dot = Rhino.Geometry.Vector3d.Multiply(horiz, north_vec)
    e_dot = Rhino.Geometry.Vector3d.Multiply(horiz, east_vec)
    if abs(n_dot) >= abs(e_dot):
        return "north" if n_dot >= 0.0 else "south"
    return "east" if e_dot >= 0.0 else "west"


def analyze_massing(
    doc,
    obj_ids=None,
    group=None,
    site_area=None,
    floor_to_floor=None,
    north_vector=(0.0, 1.0, 0.0),
):
    """Compute volume, GFA, COS/FAR, envelope area, and facade orientation breakdown."""
    doc = _resolve_doc(doc)
    breps, resolved_ids = _collect_breps(doc, obj_ids=obj_ids, group=group)
    if not breps:
        return {"ok": False, "reason": "No matching Breps found."}

    north = Rhino.Geometry.Vector3d(float(north_vector[0]), float(north_vector[1]), 0.0)
    if not north.Unitize():
        north = Rhino.Geometry.Vector3d(0.0, 1.0, 0.0)
    east = Rhino.Geometry.Vector3d.CrossProduct(north, Rhino.Geometry.Vector3d.ZAxis)
    east.Unitize()

    total_volume = 0.0
    total_surface_area = 0.0
    orient_areas = {
        "north": 0.0,
        "east": 0.0,
        "south": 0.0,
        "west": 0.0,
        "roof": 0.0,
        "underside": 0.0,
    }

    for b in breps:
        if b.IsSolid:
            vmp = Rhino.Geometry.VolumeMassProperties.Compute(b)
            if vmp is not None:
                total_volume += float(vmp.Volume)
        mesh = _brep_to_joined_mesh(b)
        if mesh is None:
            continue
        verts = mesh.Vertices
        for fi in range(mesh.Faces.Count):
            face = mesh.Faces[fi]
            p0 = Rhino.Geometry.Point3d(verts[face.A])
            p1 = Rhino.Geometry.Point3d(verts[face.B])
            p2 = Rhino.Geometry.Point3d(verts[face.C])
            area = _triangle_area(p0, p1, p2)
            fn = Rhino.Geometry.Vector3d(mesh.FaceNormals[fi])
            if fn.Unitize():
                bucket = _classify_normal(fn, north, east)
                orient_areas[bucket] += area
            total_surface_area += area

    envelope_wall_area = (
        orient_areas["north"]
        + orient_areas["east"]
        + orient_areas["south"]
        + orient_areas["west"]
    )
    compactness = (total_surface_area / total_volume) if total_volume > 0.0 else None

    result = {
        "ok": True,
        "units": str(doc.ModelUnitSystem),
        "object_count": len(breps),
        "object_ids": resolved_ids,
        "total_volume": round(total_volume, 4),
        "total_surface_area": round(total_surface_area, 4),
        "envelope_wall_area": round(envelope_wall_area, 4),
        "surface_to_volume_ratio": round(compactness, 6) if compactness is not None else None,
        "orientation_areas": {k: round(v, 4) for k, v in orient_areas.items()},
    }

    if floor_to_floor is not None:
        gfa_data = slice_floor_plates(doc, resolved_ids, floor_to_floor)
        result["floor_analysis"] = gfa_data
        if site_area is not None and float(site_area) > 0.0:
            s_area = float(site_area)
            result["site_area"] = s_area
            result["cos_site_coverage"] = round(gfa_data["footprint_area"] / s_area, 4)
            result["far_cus"] = round(gfa_data["total_gfa"] / s_area, 4)

    return result


def analyze_draft_angles(
    doc,
    obj_ids,
    pull_vector=(0.0, 0.0, 1.0),
    min_draft_deg=2.0,
    bidirectional=True,
    side_action_vectors=None,
):
    """Evaluate mold draft angles by mesh face area against pull_vector."""
    doc = _resolve_doc(doc)
    breps, resolved_ids = _collect_breps(doc, obj_ids=obj_ids)
    if not breps:
        return {"ok": False, "reason": "No matching Breps found."}

    pull = Rhino.Geometry.Vector3d(float(pull_vector[0]), float(pull_vector[1]), float(pull_vector[2]))
    if not pull.Unitize():
        raise ValueError("pull_vector cannot be zero length.")

    side_vecs = []
    if side_action_vectors:
        for sv_raw in side_action_vectors:
            sv = Rhino.Geometry.Vector3d(float(sv_raw[0]), float(sv_raw[1]), float(sv_raw[2]))
            if sv.Unitize():
                side_vecs.append(sv)

    min_draft = float(min_draft_deg)
    buckets = {
        "positive_draft_cavity": 0.0,
        "positive_draft_core": 0.0,
        "side_action_draft": 0.0,
        "insufficient_draft": 0.0,
        "vertical": 0.0,
        "undercut": 0.0,
        "horizontal_top_bottom": 0.0,
    }
    total_area = 0.0
    min_side_draft = None

    for b in breps:
        mesh = _brep_to_joined_mesh(b)
        if mesh is None:
            continue
        verts = mesh.Vertices
        for fi in range(mesh.Faces.Count):
            face = mesh.Faces[fi]
            p0 = Rhino.Geometry.Point3d(verts[face.A])
            p1 = Rhino.Geometry.Point3d(verts[face.B])
            p2 = Rhino.Geometry.Point3d(verts[face.C])
            area = _triangle_area(p0, p1, p2)
            if area <= 0.0:
                continue
            fn = Rhino.Geometry.Vector3d(mesh.FaceNormals[fi])
            if not fn.Unitize():
                continue

            dot_val = max(-1.0, min(1.0, Rhino.Geometry.Vector3d.Multiply(fn, pull)))
            angle_to_pull = math.degrees(math.acos(dot_val))
            draft_deg = 90.0 - angle_to_pull
            total_area += area

            if abs(draft_deg) >= 85.0:
                buckets["horizontal_top_bottom"] += area
                continue

            if bidirectional:
                if draft_deg >= min_draft:
                    buckets["positive_draft_cavity"] += area
                    if min_side_draft is None or draft_deg < min_side_draft:
                        min_side_draft = draft_deg
                    continue
                if draft_deg <= -min_draft:
                    buckets["positive_draft_core"] += area
                    core_draft = abs(draft_deg)
                    if min_side_draft is None or core_draft < min_side_draft:
                        min_side_draft = core_draft
                    continue

                matched_side = False
                for sv in side_vecs:
                    s_dot = max(-1.0, min(1.0, Rhino.Geometry.Vector3d.Multiply(fn, sv)))
                    s_draft = 90.0 - math.degrees(math.acos(s_dot))
                    if s_draft >= min_draft:
                        buckets["side_action_draft"] += area
                        matched_side = True
                        break
                if matched_side:
                    continue

                eff_draft = abs(draft_deg)
                if eff_draft <= 0.25:
                    buckets["vertical"] += area
                else:
                    buckets["insufficient_draft"] += area
                if min_side_draft is None or eff_draft < min_side_draft:
                    min_side_draft = eff_draft
            else:
                if draft_deg >= min_draft:
                    buckets["positive_draft_cavity"] += area
                    if min_side_draft is None or draft_deg < min_side_draft:
                        min_side_draft = draft_deg
                    continue

                matched_side = False
                for sv in side_vecs:
                    s_dot = max(-1.0, min(1.0, Rhino.Geometry.Vector3d.Multiply(fn, sv)))
                    s_draft = 90.0 - math.degrees(math.acos(s_dot))
                    if s_draft >= min_draft:
                        buckets["side_action_draft"] += area
                        matched_side = True
                        break
                if matched_side:
                    continue

                if draft_deg < -0.25:
                    buckets["undercut"] += area
                elif abs(draft_deg) <= 0.25:
                    buckets["vertical"] += area
                else:
                    buckets["insufficient_draft"] += area
                if min_side_draft is None or draft_deg < min_side_draft:
                    min_side_draft = draft_deg

    if total_area <= 0.0:
        return {"ok": False, "reason": "Zero surface area measured."}

    area_out = {k: round(v, 4) for k, v in buckets.items()}
    pos_total = buckets["positive_draft_cavity"] + buckets["positive_draft_core"]
    area_out["positive_draft"] = round(pos_total, 4)

    percentages = {k: round((v / total_area) * 100.0, 2) for k, v in buckets.items()}
    percentages["positive_draft"] = round((pos_total / total_area) * 100.0, 2)

    passed = (
        buckets["undercut"] <= 1e-6
        and buckets["vertical"] <= 1e-6
        and buckets["insufficient_draft"] <= 1e-6
    )

    return {
        "ok": True,
        "passed": passed,
        "mode": "bidirectional_cavity_core" if bidirectional else "unidirectional_cavity",
        "units": str(doc.ModelUnitSystem),
        "object_ids": resolved_ids,
        "min_draft_target_deg": min_draft,
        "min_side_draft_deg": round(min_side_draft, 3) if min_side_draft is not None else None,
        "total_area": round(total_area, 4),
        "area_by_class": area_out,
        "percentage_by_class": percentages,
    }


def analyze_wall_thickness(
    doc,
    obj_id,
    min_thickness,
    sample_count=400,
    opposing_dot_threshold=-0.5,
):
    """Estimate local wall thickness via inward normal raycasting with corner filtering."""
    doc = _resolve_doc(doc)
    tol = float(doc.ModelAbsoluteTolerance)
    breps, resolved_ids = _collect_breps(doc, obj_ids=[obj_id])
    if not breps:
        return {"ok": False, "reason": "Object is not a valid Brep/Extrusion/SubD."}

    brep = breps[0]
    mesh = _brep_to_joined_mesh(brep)
    if mesh is None or mesh.Faces.Count == 0:
        return {"ok": False, "reason": "Failed to generate analysis mesh."}

    face_count = mesh.Faces.Count
    step = max(1, int(face_count // max(1, int(sample_count))))
    offset = max(tol * 10.0, 1e-4)
    hit_search_tol = max(tol * 20.0, 0.1)
    verts = mesh.Vertices
    raw_thicknesses = []
    thicknesses = []
    corner_artifacts = 0

    for fi in range(0, face_count, step):
        face = mesh.Faces[fi]
        p0 = Rhino.Geometry.Point3d(verts[face.A])
        p1 = Rhino.Geometry.Point3d(verts[face.B])
        p2 = Rhino.Geometry.Point3d(verts[face.C])
        centroid = Rhino.Geometry.Point3d(
            (p0.X + p1.X + p2.X) / 3.0,
            (p0.Y + p1.Y + p2.Y) / 3.0,
            (p0.Z + p1.Z + p2.Z) / 3.0,
        )
        fn = Rhino.Geometry.Vector3d(mesh.FaceNormals[fi])
        if not fn.Unitize():
            continue

        inward = -fn
        origin = centroid + inward * offset
        ray = Rhino.Geometry.Ray3d(origin, inward)
        t_hit = Rhino.Geometry.Intersect.Intersection.MeshRay(mesh, ray)
        if t_hit > 0.0:
            measured = float(t_hit) + offset
            raw_thicknesses.append(measured)

            hit_pt = ray.PointAt(t_hit)
            mp = mesh.ClosestMeshPoint(hit_pt, hit_search_tol)
            if mp is not None:
                hit_normal = Rhino.Geometry.Vector3d(mesh.FaceNormals[mp.FaceIndex])
                if hit_normal.Unitize():
                    dot_opp = Rhino.Geometry.Vector3d.Multiply(fn, hit_normal)
                    if dot_opp > float(opposing_dot_threshold):
                        corner_artifacts += 1
                        continue

            thicknesses.append(measured)

    if not raw_thicknesses:
        return {"ok": False, "reason": "No opposing wall ray hits detected."}

    fallback_unfiltered = False
    if not thicknesses:
        thicknesses = list(raw_thicknesses)
        fallback_unfiltered = True

    thicknesses.sort()
    raw_min = min(raw_thicknesses)
    n = len(thicknesses)
    min_val = thicknesses[0]
    p05_val = thicknesses[max(0, int(0.05 * (n - 1)))]
    p10_val = thicknesses[max(0, int(0.10 * (n - 1)))]
    median_val = thicknesses[n // 2]
    max_val = thicknesses[-1]
    thin_count = sum(1 for val in thicknesses if val < float(min_thickness))
    thin_ratio = float(thin_count) / float(n)

    return {
        "ok": True,
        "passed": min_val >= float(min_thickness),
        "units": str(doc.ModelUnitSystem),
        "object_id": resolved_ids[0],
        "sample_count": n,
        "corner_artifacts_filtered": corner_artifacts,
        "fallback_unfiltered": fallback_unfiltered,
        "min_thickness_target": float(min_thickness),
        "min_measured": round(min_val, 4),
        "p05_measured": round(p05_val, 4),
        "p10_measured": round(p10_val, 4),
        "median_measured": round(median_val, 4),
        "max_measured": round(max_val, 4),
        "raw_min_unfiltered": round(raw_min, 4),
        "thin_sample_ratio": round(thin_ratio, 4),
    }


def check_export_readiness(doc, obj_ids, target_format="STEP", verify_step_write=False):
    """Validate watertightness, manifoldness, volume, and unit readiness for export."""
    doc = _resolve_doc(doc)
    fmt = str(target_format).upper()
    if fmt not in ("STEP", "STL", "3MF"):
        raise ValueError("Unsupported export target_format: {}".format(target_format))

    breps, resolved_ids = _collect_breps(doc, obj_ids=obj_ids)
    units = str(doc.ModelUnitSystem)
    parts = []
    all_ready = len(breps) > 0

    for idx, b in enumerate(breps):
        naked = b.DuplicateNakedEdgeCurves(True, False)
        naked_count = len(naked) if naked else 0
        non_manifold = 0
        for edge in b.Edges:
            if edge.Valence == Rhino.Geometry.EdgeAdjacency.NonManifold:
                non_manifold += 1

        vmp = Rhino.Geometry.VolumeMassProperties.Compute(b) if b.IsSolid else None
        vol = round(float(vmp.Volume), 6) if vmp is not None else 0.0
        part_ok = bool(b.IsValid) and bool(b.IsSolid) and naked_count == 0 and non_manifold == 0 and vol > 0.0
        if not part_ok:
            all_ready = False

        parts.append({
            "id": resolved_ids[idx],
            "ready": part_ok,
            "is_valid": bool(b.IsValid),
            "is_solid": bool(b.IsSolid),
            "naked_edge_count": naked_count,
            "non_manifold_edge_count": non_manifold,
            "volume": vol,
        })

    warnings = []
    if fmt in ("STL", "3MF") and units != "Millimeters":
        warnings.append("Document units are '{}'; verify slicer expects Millimeters.".format(units))

    step_dry_run = None
    if fmt == "STEP" and verify_step_write and all_ready:
        fd, tmp_path = tempfile.mkstemp(suffix=".stp")
        os.close(fd)
        try:
            opts = Rhino.FileIO.FileStpWriteOptions()
            ok_write = bool(Rhino.FileIO.FileStp.Write(tmp_path, doc, opts))
            size_bytes = os.path.getsize(tmp_path) if os.path.isfile(tmp_path) else 0
            step_ok = ok_write and size_bytes > 0
            step_dry_run = {
                "verified": step_ok,
                "bytes": int(size_bytes),
                "error": None if step_ok else "FileStp.Write returned empty or failed.",
            }
            if not step_ok:
                all_ready = False
        except Exception as exc:
            step_dry_run = {"verified": False, "bytes": 0, "error": str(exc)}
            all_ready = False
        finally:
            try:
                if os.path.isfile(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    res = {
        "ok": all_ready,
        "target_format": fmt,
        "units": units,
        "tolerance": float(doc.ModelAbsoluteTolerance),
        "checked_count": len(parts),
        "warnings": warnings,
        "parts": parts,
    }
    if step_dry_run is not None:
        res["step_dry_run"] = step_dry_run
    return res
