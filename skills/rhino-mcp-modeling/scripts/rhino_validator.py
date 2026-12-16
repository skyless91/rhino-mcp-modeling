# -*- coding: utf-8 -*-
"""Geometric integrity auditor and clash detector for Rhino 9 MCP workflows.

Targeted natively at Rhino 9 (CPython 3 / RhinoCommon 9 / RhinoMCP).
"""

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


def _bbox_to_dict(bbox):
    if bbox is None or not bbox.IsValid:
        return None
    size = bbox.Diagonal
    center = bbox.Center
    return {
        "min": [round(bbox.Min.X, 6), round(bbox.Min.Y, 6), round(bbox.Min.Z, 6)],
        "max": [round(bbox.Max.X, 6), round(bbox.Max.Y, 6), round(bbox.Max.Z, 6)],
        "size": [round(size.X, 6), round(size.Y, 6), round(size.Z, 6)],
        "center": [round(center.X, 6), round(center.Y, 6), round(center.Z, 6)],
    }


def _to_brep(geom):
    if isinstance(geom, Rhino.Geometry.Brep):
        return geom
    if isinstance(geom, Rhino.Geometry.Extrusion):
        return geom.ToBrep()
    if isinstance(geom, Rhino.Geometry.SubD):
        return geom.ToBrep()
    return None


def _count_non_manifold_edges(brep):
    count = 0
    for edge in brep.Edges:
        if edge.Valence == Rhino.Geometry.EdgeAdjacency.NonManifold:
            count += 1
    return count


def audit_object(doc, obj_id):
    """Inspect a single Rhino object for validity, watertightness, and mass props."""
    doc = _resolve_doc(doc)
    guid = _coerce_guid(obj_id)
    obj = doc.Objects.FindId(guid)
    if obj is None or obj.IsDeleted:
        return {
            "id": str(guid),
            "found": False,
            "issues": ["OBJECT_NOT_FOUND"],
        }

    geom = obj.Geometry
    if geom is None:
        return {
            "id": str(guid),
            "found": True,
            "name": obj.Attributes.Name or "",
            "issues": ["NULL_GEOMETRY"],
        }

    issues = []
    is_valid = bool(geom.IsValid)
    if not is_valid:
        issues.append("INVALID_GEOMETRY")

    bb = geom.GetBoundingBox(True)
    layer_name = ""
    if 0 <= obj.Attributes.LayerIndex < doc.Layers.Count:
        layer_name = doc.Layers[obj.Attributes.LayerIndex].FullPath

    report = {
        "id": str(obj.Id),
        "found": True,
        "name": obj.Attributes.Name or "",
        "layer": layer_name,
        "type": geom.GetType().Name,
        "ai_group": obj.Attributes.GetUserString("ai_group") or "",
        "ai_part": obj.Attributes.GetUserString("ai_part") or "",
        "is_valid": is_valid,
        "is_solid": None,
        "naked_edge_count": None,
        "non_manifold_edge_count": None,
        "volume": None,
        "area": None,
        "bbox": _bbox_to_dict(bb),
        "issues": issues,
    }

    brep = _to_brep(geom)
    if brep is not None:
        is_solid = bool(brep.IsSolid)
        naked_edges = brep.DuplicateNakedEdgeCurves(True, False)
        naked_count = len(naked_edges) if naked_edges else 0
        non_manifold_count = _count_non_manifold_edges(brep)

        if not is_solid or naked_count > 0:
            issues.append("OPEN_BREP")
        if non_manifold_count > 0:
            issues.append("NON_MANIFOLD")

        amp = Rhino.Geometry.AreaMassProperties.Compute(brep)
        area_val = round(float(amp.Area), 6) if amp is not None else 0.0
        vol_val = 0.0
        if is_solid:
            vmp = Rhino.Geometry.VolumeMassProperties.Compute(brep)
            vol_val = round(float(vmp.Volume), 6) if vmp is not None else 0.0
            if vol_val <= 0.0:
                issues.append("ZERO_VOLUME")

        report["is_solid"] = is_solid
        report["naked_edge_count"] = naked_count
        report["non_manifold_edge_count"] = non_manifold_count
        report["area"] = area_val
        report["volume"] = vol_val

    elif isinstance(geom, Rhino.Geometry.Mesh):
        is_closed = bool(geom.IsClosed)
        naked_edges = geom.GetNakedEdges()
        naked_count = len(naked_edges) if naked_edges else 0
        if not is_closed or naked_count > 0:
            issues.append("OPEN_BREP")

        amp = Rhino.Geometry.AreaMassProperties.Compute(geom)
        area_val = round(float(amp.Area), 6) if amp is not None else 0.0
        vol_val = 0.0
        if is_closed:
            vmp = Rhino.Geometry.VolumeMassProperties.Compute(geom)
            vol_val = round(float(vmp.Volume), 6) if vmp is not None else 0.0
            if vol_val <= 0.0:
                issues.append("ZERO_VOLUME")

        report["is_solid"] = is_closed
        report["naked_edge_count"] = naked_count
        report["non_manifold_edge_count"] = 0
        report["area"] = area_val
        report["volume"] = vol_val

    elif isinstance(geom, Rhino.Geometry.Curve):
        report["length"] = round(float(geom.GetLength()), 6)
        report["is_closed"] = bool(geom.IsClosed)

    return report


def audit_objects(doc=None, obj_ids=None, layer_prefix=None, group=None, include_hidden=False):
    """Aggregate geometric audits across filtered or explicit Rhino objects."""
    doc = _resolve_doc(doc)
    target_ids = []

    if obj_ids is not None:
        target_ids = [_coerce_guid(oid) for oid in obj_ids]
    else:
        settings = Rhino.DocObjects.ObjectEnumeratorSettings()
        settings.DeletedObjects = False
        settings.NormalObjects = True
        settings.HiddenObjects = bool(include_hidden)
        settings.LockedObjects = True

        for obj in doc.Objects.GetObjectList(settings):
            if obj is None or obj.IsDeleted:
                continue
            if group is not None and obj.Attributes.GetUserString("ai_group") != str(group):
                continue
            if layer_prefix is not None:
                lidx = obj.Attributes.LayerIndex
                lpath = doc.Layers[lidx].FullPath if 0 <= lidx < doc.Layers.Count else ""
                if not lpath.startswith(layer_prefix):
                    continue
            target_ids.append(obj.Id)

    reports = []
    issue_count = 0
    for oid in target_ids:
        rep = audit_object(doc, oid)
        reports.append(rep)
        if rep.get("issues"):
            issue_count += len(rep["issues"])

    return {
        "passed": issue_count == 0 and len(reports) > 0,
        "units": str(doc.ModelUnitSystem),
        "tolerance": float(doc.ModelAbsoluteTolerance),
        "checked_count": len(reports),
        "issue_count": issue_count,
        "objects": reports,
    }


def _bboxes_overlap(bb_a, bb_b, tol):
    if not bb_a.IsValid or not bb_b.IsValid:
        return False
    if bb_a.Max.X + tol < bb_b.Min.X or bb_b.Max.X + tol < bb_a.Min.X:
        return False
    if bb_a.Max.Y + tol < bb_b.Min.Y or bb_b.Max.Y + tol < bb_a.Min.Y:
        return False
    if bb_a.Max.Z + tol < bb_b.Min.Z or bb_b.Max.Z + tol < bb_a.Min.Z:
        return False
    return True


def check_clashes(doc, ids_a, ids_b, tol=None):
    """Detect Brep-Brep clashes between two object ID sets using BBox broadphase."""
    doc = _resolve_doc(doc)
    tol = float(tol) if tol is not None else float(doc.ModelAbsoluteTolerance)

    items_a = []
    for raw_id in ids_a:
        obj = doc.Objects.FindId(_coerce_guid(raw_id))
        if obj is None or obj.IsDeleted or obj.Geometry is None:
            continue
        brep = _to_brep(obj.Geometry)
        if brep is not None:
            items_a.append((obj.Id, obj.Attributes.Name or "", brep, brep.GetBoundingBox(True)))

    items_b = []
    for raw_id in ids_b:
        obj = doc.Objects.FindId(_coerce_guid(raw_id))
        if obj is None or obj.IsDeleted or obj.Geometry is None:
            continue
        brep = _to_brep(obj.Geometry)
        if brep is not None:
            items_b.append((obj.Id, obj.Attributes.Name or "", brep, brep.GetBoundingBox(True)))

    clashes = []
    seen_pairs = set()

    for id_a, name_a, brep_a, bb_a in items_a:
        for id_b, name_b, brep_b, bb_b in items_b:
            if id_a == id_b:
                continue
            pair_key = tuple(sorted([str(id_a), str(id_b)]))
            if pair_key in seen_pairs:
                continue
            if not _bboxes_overlap(bb_a, bb_b, tol):
                continue

            res = Rhino.Geometry.Intersect.Intersection.BrepBrep(brep_a, brep_b, tol)
            ok = res[0]
            curves = res[1]
            points = res[2]
            curve_count = len(curves) if curves is not None else 0
            point_count = len(points) if points is not None else 0

            if ok and (curve_count > 0 or point_count > 0):
                seen_pairs.add(pair_key)
                clashes.append({
                    "id_a": str(id_a),
                    "name_a": name_a,
                    "id_b": str(id_b),
                    "name_b": name_b,
                    "intersection_curves": curve_count,
                    "intersection_points": point_count,
                })

    return {
        "passed": len(clashes) == 0,
        "tolerance": tol,
        "clash_count": len(clashes),
        "clashes": clashes,
    }


def _sample_brep_vertices(brep, sample_count):
    meshes = Rhino.Geometry.Mesh.CreateFromBrep(brep, Rhino.Geometry.MeshingParameters.Default)
    if not meshes:
        return []
    all_pts = []
    for m in meshes:
        verts = m.Vertices
        for i in range(verts.Count):
            all_pts.append(Rhino.Geometry.Point3d(verts[i]))
    if not all_pts:
        return []
    step = max(1, int(len(all_pts) // max(1, int(sample_count))))
    return all_pts[::step]


def measure_min_clearance(doc, ids_a, ids_b, min_required=None, sample_count=300, tol=None):
    """Measure minimum Euclidean clearance between two Brep/Extrusion/SubD object sets."""
    doc = _resolve_doc(doc)
    clash_report = check_clashes(doc, ids_a, ids_b, tol=tol)
    if clash_report["clash_count"] > 0:
        return {
            "ok": True,
            "units": str(doc.ModelUnitSystem),
            "clashing": True,
            "min_clearance": 0.0,
            "min_required": float(min_required) if min_required is not None else None,
            "passed": False,
            "clashes": clash_report["clashes"],
        }

    items_a = []
    for raw_id in ids_a:
        obj = doc.Objects.FindId(_coerce_guid(raw_id))
        if obj is None or obj.IsDeleted or obj.Geometry is None:
            continue
        brep = _to_brep(obj.Geometry)
        if brep is not None:
            items_a.append((str(obj.Id), brep))

    items_b = []
    for raw_id in ids_b:
        obj = doc.Objects.FindId(_coerce_guid(raw_id))
        if obj is None or obj.IsDeleted or obj.Geometry is None:
            continue
        brep = _to_brep(obj.Geometry)
        if brep is not None:
            items_b.append((str(obj.Id), brep))

    if not items_a or not items_b:
        return {"ok": False, "reason": "Missing valid Brep/Extrusion/SubD objects in ids_a or ids_b."}

    min_dist = None
    closest_pair = None
    best_pt_a = None
    best_pt_b = None

    for id_a, brep_a in items_a:
        pts_a = _sample_brep_vertices(brep_a, sample_count)
        for id_b, brep_b in items_b:
            if id_a == id_b:
                continue
            pts_b = _sample_brep_vertices(brep_b, sample_count)

            for pa in pts_a:
                pb = brep_b.ClosestPoint(pa)
                d = pa.DistanceTo(pb)
                if min_dist is None or d < min_dist:
                    min_dist = d
                    closest_pair = {"id_a": id_a, "id_b": id_b}
                    best_pt_a = [round(pa.X, 4), round(pa.Y, 4), round(pa.Z, 4)]
                    best_pt_b = [round(pb.X, 4), round(pb.Y, 4), round(pb.Z, 4)]

            for pb in pts_b:
                pa = brep_a.ClosestPoint(pb)
                d = pb.DistanceTo(pa)
                if min_dist is None or d < min_dist:
                    min_dist = d
                    closest_pair = {"id_a": id_a, "id_b": id_b}
                    best_pt_a = [round(pa.X, 4), round(pa.Y, 4), round(pa.Z, 4)]
                    best_pt_b = [round(pb.X, 4), round(pb.Y, 4), round(pb.Z, 4)]

    if min_dist is None:
        return {"ok": False, "reason": "No distinct object pairs available to measure."}

    passed = True if min_required is None else (min_dist >= float(min_required))
    return {
        "ok": True,
        "units": str(doc.ModelUnitSystem),
        "clashing": False,
        "min_clearance": round(float(min_dist), 4),
        "min_required": float(min_required) if min_required is not None else None,
        "passed": passed,
        "closest_pair": closest_pair,
        "point_a": best_pt_a,
        "point_b": best_pt_b,
    }


def audit_curves(
    doc=None,
    obj_ids=None,
    layer_prefix=None,
    group=None,
    gap_tolerance=None,
    zero_length_tol=0.001,
    auto_fix=False,
):
    """Validate 2D/3D curves for zero-length segments, endpoint gaps, and duplicates."""
    doc = _resolve_doc(doc)
    gap_tol = float(gap_tolerance) if gap_tolerance is not None else float(doc.ModelAbsoluteTolerance)
    zero_tol = float(zero_length_tol)

    settings = Rhino.DocObjects.ObjectEnumeratorSettings()
    settings.DeletedObjects = False
    settings.NormalObjects = True
    settings.HiddenObjects = True
    settings.LockedObjects = False

    curve_items = []
    if obj_ids is not None:
        for raw_id in obj_ids:
            obj = doc.Objects.FindId(_coerce_guid(raw_id))
            if obj is not None and not obj.IsDeleted and isinstance(obj.Geometry, Rhino.Geometry.Curve):
                curve_items.append(obj)
    else:
        for obj in doc.Objects.GetObjectList(settings):
            if obj is None or obj.IsDeleted or not isinstance(obj.Geometry, Rhino.Geometry.Curve):
                continue
            if group is not None and obj.Attributes.GetUserString("ai_group") != str(group):
                continue
            if layer_prefix is not None:
                lidx = obj.Attributes.LayerIndex
                lpath = doc.Layers[lidx].FullPath if 0 <= lidx < doc.Layers.Count else ""
                if not lpath.startswith(layer_prefix):
                    continue
            curve_items.append(obj)

    issues = []
    endpoints = []
    valid_curves = []
    curve_summaries = []

    for obj in curve_items:
        crv = obj.Geometry
        length = float(crv.GetLength())
        is_closed = bool(crv.IsClosed)
        sid = str(obj.Id)
        curve_summaries.append({
            "id": sid,
            "name": obj.Attributes.Name or "",
            "length": round(length, 6),
            "is_closed": is_closed,
        })
        if length < zero_tol:
            issues.append({
                "type": "zero_length",
                "severity": "error",
                "object_ids": [sid],
                "length": round(length, 6),
            })
            continue
        valid_curves.append((obj, crv, length))
        if not is_closed:
            endpoints.append((sid, "start", crv.PointAtStart))
            endpoints.append((sid, "end", crv.PointAtEnd))

    # Endpoint gap detection
    seen_gaps = set()
    fixes = []
    for i in range(len(endpoints)):
        id_a, role_a, pt_a = endpoints[i]
        for j in range(i + 1, len(endpoints)):
            id_b, role_b, pt_b = endpoints[j]
            if id_a == id_b:
                continue
            dist = pt_a.DistanceTo(pt_b)
            if 0.0 < dist < gap_tol:
                key = tuple(sorted([(id_a, role_a), (id_b, role_b)]))
                if key not in seen_gaps:
                    seen_gaps.add(key)
                    mid = Rhino.Geometry.Point3d(
                        0.5 * (pt_a.X + pt_b.X),
                        0.5 * (pt_a.Y + pt_b.Y),
                        0.5 * (pt_a.Z + pt_b.Z),
                    )
                    issues.append({
                        "type": "endpoint_gap",
                        "severity": "warning",
                        "object_ids": [id_a, id_b],
                        "distance": round(float(dist), 6),
                        "midpoint": [round(mid.X, 6), round(mid.Y, 6), round(mid.Z, 6)],
                    })
                    if auto_fix:
                        fixes.append((id_a, role_a, mid))
                        fixes.append((id_b, role_b, mid))

    # Duplicate curve detection (matching length + endpoints)
    seen_dups = set()
    for i in range(len(valid_curves)):
        obj_a, crv_a, len_a = valid_curves[i]
        for j in range(i + 1, len(valid_curves)):
            obj_b, crv_b, len_b = valid_curves[j]
            if abs(len_a - len_b) > gap_tol:
                continue
            same_dir = (
                crv_a.PointAtStart.DistanceTo(crv_b.PointAtStart) <= gap_tol
                and crv_a.PointAtEnd.DistanceTo(crv_b.PointAtEnd) <= gap_tol
            )
            rev_dir = (
                crv_a.PointAtStart.DistanceTo(crv_b.PointAtEnd) <= gap_tol
                and crv_a.PointAtEnd.DistanceTo(crv_b.PointAtStart) <= gap_tol
            )
            if same_dir or rev_dir:
                mid_a = crv_a.PointAtNormalizedLength(0.5)
                mid_b = crv_b.PointAtNormalizedLength(0.5)
                if mid_a.DistanceTo(mid_b) <= gap_tol:
                    pair = tuple(sorted([str(obj_a.Id), str(obj_b.Id)]))
                    if pair not in seen_dups:
                        seen_dups.add(pair)
                        issues.append({
                            "type": "duplicate_curve",
                            "severity": "warning",
                            "object_ids": list(pair),
                        })

    fixed_count = 0
    if auto_fix and fixes:
        undo_sn = doc.BeginUndoRecord("AI: Auto-fix curve endpoint gaps")
        try:
            by_id = {}
            for oid_str, role, mid_pt in fixes:
                by_id.setdefault(oid_str, []).append((role, mid_pt))
            for oid_str, ops in by_id.items():
                guid = _coerce_guid(oid_str)
                obj = doc.Objects.FindId(guid)
                if obj is None or obj.IsDeleted or not isinstance(obj.Geometry, Rhino.Geometry.Curve):
                    continue
                nc = obj.Geometry.ToNurbsCurve()
                if nc is None:
                    continue
                changed = False
                for role, mid_pt in ops:
                    if role == "start":
                        changed = nc.SetStartPoint(mid_pt) or changed
                    elif role == "end":
                        changed = nc.SetEndPoint(mid_pt) or changed
                if changed and doc.Objects.Replace(guid, nc):
                    fixed_count += 1
        finally:
            if undo_sn > 0:
                doc.EndUndoRecord(undo_sn)
            doc.Views.Redraw()

    return {
        "ok": True,
        "passed": len(issues) == 0 and len(curve_items) > 0,
        "units": str(doc.ModelUnitSystem),
        "tolerance": float(doc.ModelAbsoluteTolerance),
        "gap_tolerance": gap_tol,
        "checked_count": len(curve_items),
        "issue_count": len(issues),
        "fixed_count": fixed_count,
        "issues": issues,
        "curves": curve_summaries,
    }
