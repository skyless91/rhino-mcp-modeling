# -*- coding: utf-8 -*-
"""Shared RhinoCommon 9 helpers for transactional modeling, layering, and tagging.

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


DEFAULT_LAYER_COLORS = {
    "ARCH::00_Site": (140, 140, 140),
    "ARCH::01_Massing": (175, 195, 215),
    "ARCH::02_Structure": (90, 110, 130),
    "ARCH::03_Envelope": (130, 185, 210),
    "ARCH::04_Floors": (210, 200, 180),
    "ARCH::05_Cores": (210, 105, 85),
    "ARCH::99_Analysis": (225, 175, 65),
    "ID::00_Reference": (140, 140, 140),
    "ID::01_Primary_Surfaces": (120, 170, 215),
    "ID::02_Solids": (185, 195, 205),
    "ID::03_Internal_Features": (110, 165, 135),
    "ID::04_Hardware": (215, 140, 65),
    "ID::99_DFM_Analysis": (220, 85, 85),
}


def _resolve_doc(doc=None):
    if doc is not None:
        return doc
    if Rhino is not None and Rhino.RhinoDoc.ActiveDoc is not None:
        return Rhino.RhinoDoc.ActiveDoc
    if sc is not None and sc.doc is not None:
        return sc.doc
    raise RuntimeError("No active Rhino 9 document available.")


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


def get_doc_context(doc=None):
    """Return grounded document units, tolerances, counts, and scene bounds."""
    doc = _resolve_doc(doc)
    scene_bbox = Rhino.Geometry.BoundingBox.Empty
    obj_count = 0
    for obj in doc.Objects:
        if obj is None or obj.IsDeleted:
            continue
        obj_count += 1
        geom = obj.Geometry
        if geom is not None:
            bb = geom.GetBoundingBox(True)
            if bb.IsValid:
                scene_bbox.Union(bb)

    active_layers = 0
    for layer in doc.Layers:
        if layer is not None and not layer.IsDeleted:
            active_layers += 1

    return {
        "units": str(doc.ModelUnitSystem),
        "tolerance": float(doc.ModelAbsoluteTolerance),
        "angle_tolerance_deg": float(doc.ModelAngleToleranceDegrees),
        "layer_count": active_layers,
        "object_count": obj_count,
        "scene_bbox": _bbox_to_dict(scene_bbox),
    }


class UndoTransaction(object):
    """Context manager wrapping Rhino operations in an atomic Undo record."""

    def __init__(self, doc, label):
        self.doc = _resolve_doc(doc)
        self.label = label or "AI RhinoMCP Operation"
        self.undo_sn = 0
        self.tracked_ids = []

    def track(self, obj_id):
        if obj_id is not None and obj_id != System.Guid.Empty:
            self.tracked_ids.append(obj_id)
        return obj_id

    def __enter__(self):
        self.undo_sn = self.doc.BeginUndoRecord(self.label)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is not None:
                for oid in self.tracked_ids:
                    try:
                        self.doc.Objects.Delete(oid, True)
                    except Exception:
                        pass
        finally:
            if self.undo_sn > 0:
                self.doc.EndUndoRecord(self.undo_sn)
            self.doc.Views.Redraw()
        return False


def ensure_layer(doc, full_path, color_rgb=None):
    """Idempotently create nested 'Parent::Child' layers and return layer index."""
    doc = _resolve_doc(doc)
    if not full_path:
        return doc.Layers.CurrentLayerIndex

    parts = [p.strip() for p in full_path.split("::") if p.strip()]
    if not parts:
        return doc.Layers.CurrentLayerIndex

    parent_id = System.Guid.Empty
    current_idx = -1
    running_path = []

    for i, name in enumerate(parts):
        running_path.append(name)
        partial = "::".join(running_path)
        idx = doc.Layers.FindByFullPath(partial, Rhino.RhinoMath.UnsetIntIndex)
        if idx == Rhino.RhinoMath.UnsetIntIndex or idx < 0:
            layer = Rhino.DocObjects.Layer()
            layer.Name = name
            if parent_id != System.Guid.Empty:
                layer.ParentLayerId = parent_id
            if color_rgb is not None and i == len(parts) - 1:
                r, g, b = color_rgb
                layer.Color = System.Drawing.Color.FromArgb(int(r), int(g), int(b))
            elif color_rgb is None and partial in DEFAULT_LAYER_COLORS:
                r, g, b = DEFAULT_LAYER_COLORS[partial]
                layer.Color = System.Drawing.Color.FromArgb(int(r), int(g), int(b))
            idx = doc.Layers.Add(layer)
            if idx < 0:
                raise RuntimeError("Failed to create layer: {}".format(partial))
        current_idx = idx
        parent_id = doc.Layers[idx].Id

    return current_idx


def add_tagged_brep(
    doc,
    brep,
    layer_path,
    group,
    part,
    level=None,
    role=None,
    extra_tags=None,
    tx=None,
):
    """Add a Brep to the document with hierarchical layer and UserString tags."""
    doc = _resolve_doc(doc)
    if brep is None:
        raise ValueError("Cannot add None brep.")

    layer_idx = ensure_layer(doc, layer_path)
    attrs = Rhino.DocObjects.ObjectAttributes()
    attrs.LayerIndex = layer_idx
    attrs.Name = "{}_{}".format(group, part) if group and part else (part or group or "ai_brep")

    if group:
        attrs.SetUserString("ai_group", str(group))
    if part:
        attrs.SetUserString("ai_part", str(part))
    if level is not None:
        attrs.SetUserString("ai_level", str(level))
    if role is not None:
        attrs.SetUserString("ai_role", str(role))
    if extra_tags:
        for k, v in extra_tags.items():
            attrs.SetUserString(str(k), str(v))

    obj_id = doc.Objects.AddBrep(brep, attrs)
    if obj_id == System.Guid.Empty:
        raise RuntimeError("Failed to add Brep '{}/{}' to document.".format(group, part))
    if tx is not None:
        tx.track(obj_id)
    return obj_id


def replace_tagged_brep(
    doc,
    obj_id,
    new_brep,
    layer_path=None,
    part=None,
    level=None,
    role=None,
    extra_tags=None,
):
    """Replace Brep geometry in-place to preserve GUID, updating layer/tags if given."""
    doc = _resolve_doc(doc)
    if new_brep is None:
        raise ValueError("Cannot replace with None brep.")

    guid = _coerce_guid(obj_id)
    obj = doc.Objects.FindId(guid)
    if obj is None or obj.IsDeleted:
        raise RuntimeError("Target object {} not found for replace.".format(guid))

    if not doc.Objects.Replace(guid, new_brep):
        raise RuntimeError("Failed to replace geometry on object {}.".format(guid))

    obj = doc.Objects.FindId(guid)
    attrs = obj.Attributes.Duplicate()
    if layer_path is not None:
        attrs.LayerIndex = ensure_layer(doc, layer_path)
    if part is not None:
        attrs.SetUserString("ai_part", str(part))
        grp = attrs.GetUserString("ai_group")
        attrs.Name = "{}_{}".format(grp, part) if grp else str(part)
    if level is not None:
        attrs.SetUserString("ai_level", str(level))
    if role is not None:
        attrs.SetUserString("ai_role", str(role))
    if extra_tags:
        for k, v in extra_tags.items():
            attrs.SetUserString(str(k), str(v))

    doc.Objects.ModifyAttributes(guid, attrs, True)
    return guid


def find_by_tag(doc, key, value, include_hidden=True, include_locked=True):
    """Return list of RhinoObject GUIDs matching UserString key == value."""
    doc = _resolve_doc(doc)
    settings = Rhino.DocObjects.ObjectEnumeratorSettings()
    settings.DeletedObjects = False
    settings.NormalObjects = True
    settings.HiddenObjects = bool(include_hidden)
    settings.LockedObjects = bool(include_locked)

    matches = []
    target_val = str(value)
    for obj in doc.Objects.GetObjectList(settings):
        if obj is None or obj.IsDeleted:
            continue
        val = obj.Attributes.GetUserString(str(key))
        if val == target_val:
            matches.append(obj.Id)
    return matches


def cleanup_empty_default_layers(
    doc,
    names=("Layer 01", "Layer 02", "Layer 03", "Layer 04", "Layer 05"),
):
    """Delete untouched empty template layers safely and return count deleted."""
    doc = _resolve_doc(doc)
    target_names = set(names)
    settings = Rhino.DocObjects.ObjectEnumeratorSettings()
    settings.DeletedObjects = False
    settings.NormalObjects = True
    settings.HiddenObjects = True
    settings.LockedObjects = True

    occupied_layer_indices = set()
    for obj in doc.Objects.GetObjectList(settings):
        if obj is not None and not obj.IsDeleted:
            occupied_layer_indices.add(obj.Attributes.LayerIndex)

    parent_ids = set()
    for layer in doc.Layers:
        if layer is not None and not layer.IsDeleted and layer.ParentLayerId != System.Guid.Empty:
            parent_ids.add(layer.ParentLayerId)

    current_idx = doc.Layers.CurrentLayerIndex
    to_delete = []
    for layer in doc.Layers:
        if layer is None or layer.IsDeleted:
            continue
        if layer.Name not in target_names:
            continue
        if layer.Index == current_idx:
            continue
        if layer.Index in occupied_layer_indices:
            continue
        if layer.Id in parent_ids:
            continue
        to_delete.append(layer.Index)

    deleted = 0
    for idx in sorted(to_delete, reverse=True):
        if doc.Layers.Delete(idx, True):
            deleted += 1
    return deleted


def delete_tagged_group(doc, group):
    """Delete all active objects tagged with ai_group == group."""
    doc = _resolve_doc(doc)
    ids = find_by_tag(doc, "ai_group", group)
    deleted = 0
    for oid in ids:
        if doc.Objects.Delete(oid, True):
            deleted += 1
    return deleted


def _coerce_guid(obj_id):
    if isinstance(obj_id, System.Guid):
        return obj_id
    return System.Guid(str(obj_id))


def get_objects_bbox(doc, obj_ids):
    """Compute unified BoundingBox dict across the specified object IDs."""
    doc = _resolve_doc(doc)
    union_bb = Rhino.Geometry.BoundingBox.Empty
    for raw_id in obj_ids:
        obj = doc.Objects.FindId(_coerce_guid(raw_id))
        if obj is None or obj.IsDeleted or obj.Geometry is None:
            continue
        bb = obj.Geometry.GetBoundingBox(True)
        if bb.IsValid:
            union_bb.Union(bb)
    return _bbox_to_dict(union_bb)


def _evaluate_boolean_result(results):
    breps = list(results) if results is not None else []
    solid_count = 0
    valid_count = 0
    naked_total = 0
    for b in breps:
        if b is None:
            continue
        if b.IsValid:
            valid_count += 1
        if b.IsSolid:
            solid_count += 1
        naked = b.DuplicateNakedEdgeCurves(True, False)
        if naked:
            naked_total += len(naked)

    ok = len(breps) > 0 and valid_count == len(breps) and solid_count == len(breps)
    diag = {
        "ok": ok,
        "result_count": len(breps),
        "valid_count": valid_count,
        "solid_count": solid_count,
        "naked_edge_count": naked_total,
    }
    return breps, diag


def safe_boolean_union(breps, tol):
    """Execute Brep.CreateBooleanUnion and return (results, diagnostics)."""
    if not breps:
        return [], {"ok": False, "reason": "No input breps", "result_count": 0}
    res = Rhino.Geometry.Brep.CreateBooleanUnion(breps, float(tol))
    return _evaluate_boolean_result(res)


def safe_boolean_difference(targets, cutters, tol):
    """Execute Brep.CreateBooleanDifference and return (results, diagnostics)."""
    if not targets or not cutters:
        return [], {"ok": False, "reason": "Missing targets or cutters", "result_count": 0}
    res = Rhino.Geometry.Brep.CreateBooleanDifference(targets, cutters, float(tol))
    return _evaluate_boolean_result(res)


def safe_ray_shoot(geometries, ray, max_reflections=1):
    """Execute Intersection.RayShoot and normalize Rhino 7/8/9 hits to Point3d list."""
    if not geometries:
        return []
    hits = Rhino.Geometry.Intersect.Intersection.RayShoot(
        geometries, ray, int(max_reflections)
    )
    if not hits:
        return []
    points = []
    for h in hits:
        pt = h.Point if hasattr(h, "Point") else h
        if pt is not None:
            points.append(pt)
    return points


def _curve_loop_normal(crv):
    pts = []
    dom = crv.Domain
    for i in range(16):
        t = dom.ParameterAt(float(i) / 16.0)
        pts.append(crv.PointAt(t))
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        p0 = pts[i]
        p1 = pts[(i + 1) % n]
        nx += (p0.Y - p1.Y) * (p0.Z + p1.Z)
        ny += (p0.Z - p1.Z) * (p0.X + p1.X)
        nz += (p0.X - p1.X) * (p0.Y + p1.Y)
    vec = Rhino.Geometry.Vector3d(nx, ny, nz)
    vec.Unitize()
    return vec


def align_loft_curves(curves, closed=False):
    """Duplicate and orient profile curves consistently to prevent loft twisting."""
    if not curves:
        return []
    aligned = [c.DuplicateCurve() for c in curves if c is not None]
    if len(aligned) <= 1:
        return aligned

    if not closed:
        ref = aligned[0]
        ref_dir = ref.PointAtEnd - ref.PointAtStart
        if not ref_dir.Unitize():
            ref_dir = ref.TangentAtStart
            ref_dir.Unitize()
        for i in range(1, len(aligned)):
            c = aligned[i]
            cur_dir = c.PointAtEnd - c.PointAtStart
            if not cur_dir.Unitize():
                cur_dir = c.TangentAtStart
                cur_dir.Unitize()
            if Rhino.Geometry.Vector3d.Multiply(ref_dir, cur_dir) < 0.0:
                c.Reverse()
            ref_dir = c.PointAtEnd - c.PointAtStart
            if not ref_dir.Unitize():
                ref_dir = c.TangentAtStart
                ref_dir.Unitize()
    else:
        ref_norm = _curve_loop_normal(aligned[0])
        for i in range(1, len(aligned)):
            c = aligned[i]
            cur_norm = _curve_loop_normal(c)
            if ref_norm.Length > 0.0 and cur_norm.Length > 0.0:
                if Rhino.Geometry.Vector3d.Multiply(ref_norm, cur_norm) < 0.0:
                    c.Reverse()
            prev_start = aligned[i - 1].PointAtStart
            ok, t = c.ClosestPoint(prev_start)
            if ok:
                c.ChangeClosedCurveSeam(t)

    return aligned


def thicken_surface_to_solid(surface_brep, thickness, tol, both_sides=False):
    """Offset a surface Brep into a closed watertight solid Brep."""
    if surface_brep is None:
        return None, {"ok": False, "reason": "Input surface_brep is None."}
    tol = float(tol)
    dist = float(thickness)
    base_brep = surface_brep

    if both_sides:
        half_res = Rhino.Geometry.Brep.CreateOffsetBrep(
            surface_brep, -0.5 * dist, False, True, tol
        )
        half_breps = list(half_res[0]) if half_res and half_res[0] else []
        if not half_breps:
            return None, {"ok": False, "reason": "Symmetric half-offset failed."}
        base_brep = half_breps[0]

    res = Rhino.Geometry.Brep.CreateOffsetBrep(base_brep, dist, True, True, tol)
    out_breps = list(res[0]) if res and res[0] else []
    if not out_breps:
        return None, {"ok": False, "reason": "CreateOffsetBrep returned no Breps."}

    if len(out_breps) > 1:
        joined = Rhino.Geometry.Brep.JoinBreps(out_breps, tol)
        if joined:
            out_breps = list(joined)

    solid = out_breps[0]
    if not solid.IsSolid:
        capped = solid.CapPlanarHoles(tol)
        if capped is not None:
            solid = capped

    naked = solid.DuplicateNakedEdgeCurves(True, False)
    naked_count = len(naked) if naked else 0
    ok = bool(solid.IsValid) and bool(solid.IsSolid) and naked_count == 0
    return (solid if ok else None), {
        "ok": ok,
        "is_valid": bool(solid.IsValid),
        "is_solid": bool(solid.IsSolid),
        "naked_edge_count": naked_count,
        "result_count": len(out_breps),
    }


def project_brep_outline_xy(brep, tol, plane_z=0.0):
    """Extract and project a Brep's perimeter curves to a horizontal XY plane."""
    if brep is None:
        return None
    tol = float(tol)
    edges = brep.DuplicateNakedEdgeCurves(True, False)
    if not edges or len(edges) == 0:
        edges = [e.DuplicateCurve() for e in brep.Edges if e is not None]
    if not edges:
        return None

    plane = Rhino.Geometry.Plane(
        Rhino.Geometry.Point3d(0.0, 0.0, float(plane_z)),
        Rhino.Geometry.Vector3d.ZAxis,
    )
    proj_edges = []
    for e in edges:
        pe = Rhino.Geometry.Curve.ProjectToPlane(e, plane)
        if pe is not None:
            proj_edges.append(pe)
    if not proj_edges:
        return None

    joined = Rhino.Geometry.Curve.JoinCurves(proj_edges, tol)
    if not joined:
        return None
    closed = [c for c in joined if c is not None and c.IsClosed]
    if not closed:
        return None
    closed.sort(key=lambda c: c.GetBoundingBox(True).Diagonal.Length, reverse=True)
    return closed[0]


def reset_document(doc=None, units="Meters", tolerance=0.01, angle_tolerance_deg=1.0):
    """Clear objects/non-default layers/undo history and set document units."""
    doc = _resolve_doc(doc)
    settings = Rhino.DocObjects.ObjectEnumeratorSettings()
    settings.HiddenObjects = True
    settings.LockedObjects = True
    settings.DeletedObjects = False

    for obj in list(doc.Objects.GetObjectList(settings)):
        doc.Objects.Delete(obj.Id, True)

    default_idx = doc.Layers.FindByFullPath("Default", Rhino.RhinoMath.UnsetIntIndex)
    if default_idx >= 0:
        doc.Layers.SetCurrentLayerIndex(default_idx, True)

    non_default = []
    for layer in doc.Layers:
        if layer is not None and not layer.IsDeleted and layer.FullPath != "Default":
            non_default.append((layer.FullPath.count("::"), layer.FullPath))
    non_default.sort(key=lambda item: item[0], reverse=True)
    for _, fp in non_default:
        idx = doc.Layers.FindByFullPath(fp, Rhino.RhinoMath.UnsetIntIndex)
        if idx >= 0:
            doc.Layers.Delete(idx, True)

    doc.ClearUndoRecords(True)
    unit_enum = getattr(Rhino.UnitSystem, str(units), None)
    if unit_enum is None:
        raise ValueError("Unsupported Rhino.UnitSystem: {}".format(units))
    doc.AdjustModelUnitSystem(unit_enum, False)
    doc.ModelAbsoluteTolerance = float(tolerance)
    doc.ModelAngleToleranceDegrees = float(angle_tolerance_deg)
    doc.Views.Redraw()

    remaining_objs = len(list(doc.Objects.GetObjectList(settings)))
    remaining_layers = [
        l.FullPath for l in doc.Layers if l is not None and not l.IsDeleted
    ]
    return {
        "units": str(doc.ModelUnitSystem),
        "tolerance": float(doc.ModelAbsoluteTolerance),
        "angle_tolerance_deg": float(doc.ModelAngleToleranceDegrees),
        "object_count": remaining_objs,
        "layers": remaining_layers,
    }
