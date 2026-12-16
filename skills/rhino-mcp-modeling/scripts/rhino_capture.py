# -*- coding: utf-8 -*-
"""Multi-view visual QA capture helper using Rhino 9 ViewCapture.

Targeted natively at Rhino 9 (CPython 3 / RhinoCommon 9 / RhinoMCP).
"""

import os
import re

try:
    import Rhino
    import System
    import scriptcontext as sc
except ImportError:
    Rhino = None
    System = None
    sc = None


_VIEW_DIRECTIONS = {
    "iso": ((-1.0, -1.0, -0.75), (0.0, 0.0, 1.0), False),
    "iso_ne": ((-1.0, -1.0, -0.75), (0.0, 0.0, 1.0), False),
    "iso_sw": ((1.0, 1.0, -0.75), (0.0, 0.0, 1.0), False),
    "iso_se": ((-1.0, 1.0, -0.75), (0.0, 0.0, 1.0), False),
    "iso_nw": ((1.0, -1.0, -0.75), (0.0, 0.0, 1.0), False),
    "eye_level": ((1.0, 0.45, -0.10), (0.0, 0.0, 1.0), False),
    "top": ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0), True),
    "bottom": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), True),
    "front": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), True),
    "back": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0), True),
    "right": ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), True),
    "left": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), True),
}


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


def _compute_framing_bbox(doc, target_ids):
    bbox = Rhino.Geometry.BoundingBox.Empty
    if target_ids:
        for raw_id in target_ids:
            obj = doc.Objects.FindId(_coerce_guid(raw_id))
            if obj is None or obj.IsDeleted or obj.Geometry is None:
                continue
            bb = obj.Geometry.GetBoundingBox(True)
            if bb.IsValid:
                bbox.Union(bb)
    else:
        settings = Rhino.DocObjects.ObjectEnumeratorSettings()
        settings.DeletedObjects = False
        settings.NormalObjects = True
        settings.HiddenObjects = False
        settings.LockedObjects = True
        for obj in doc.Objects.GetObjectList(settings):
            if obj is None or obj.IsDeleted or not obj.Visible or obj.Geometry is None:
                continue
            bb = obj.Geometry.GetBoundingBox(True)
            if bb.IsValid:
                bbox.Union(bb)

    if not bbox.IsValid:
        bbox = Rhino.Geometry.BoundingBox(
            Rhino.Geometry.Point3d(-10.0, -10.0, -10.0),
            Rhino.Geometry.Point3d(10.0, 10.0, 10.0),
        )
    else:
        diag = max(bbox.Diagonal.Length, 1.0)
        pad = diag * 0.12
        bbox.Inflate(pad)
    return bbox


def capture_views(
    doc,
    output_dir,
    target_ids=None,
    views=("iso", "top", "front", "right"),
    width=1024,
    height=768,
    display_mode="Shaded",
    prefix="qa",
):
    """Capture framed viewport PNGs and restore original camera and mode."""
    doc = _resolve_doc(doc)
    view = doc.Views.ActiveView
    if view is None:
        raise RuntimeError("No active Rhino viewport available for capture.")

    if not os.path.isdir(output_dir):
        os.makedirs(output_dir)

    vp = view.ActiveViewport
    orig_loc = Rhino.Geometry.Point3d(vp.CameraLocation)
    orig_target = Rhino.Geometry.Point3d(vp.CameraTarget)
    orig_up = Rhino.Geometry.Vector3d(vp.CameraUp)
    orig_parallel = bool(vp.IsParallelProjection)
    orig_mode = vp.DisplayMode

    is_multi_mode = isinstance(display_mode, (list, tuple))
    modes = [str(m) for m in display_mode] if is_multi_mode else [str(display_mode)]

    bbox = _compute_framing_bbox(doc, target_ids)
    center = bbox.Center
    dist = max(bbox.Diagonal.Length * 1.4, 5.0)
    captured = []

    try:
        vc = Rhino.Display.ViewCapture()
        vc.Width = int(width)
        vc.Height = int(height)
        vc.ScaleScreenItems = False
        vc.DrawAxes = True
        vc.DrawGrid = True
        vc.DrawGridAxes = True
        vc.TransparentBackground = False

        for mode_name in modes:
            mode_desc = Rhino.Display.DisplayModeDescription.FindByName(mode_name)
            if mode_desc is not None:
                vp.DisplayMode = mode_desc
            mode_tag = re.sub(r"[^a-z0-9]+", "", mode_name.lower()) or "mode"

            for vname in views:
                key = str(vname).lower()
                if key not in _VIEW_DIRECTIONS:
                    raise ValueError("Unsupported view name: {}".format(vname))
                dir_tuple, up_tuple, is_parallel = _VIEW_DIRECTIONS[key]

                direction = Rhino.Geometry.Vector3d(dir_tuple[0], dir_tuple[1], dir_tuple[2])
                direction.Unitize()
                up_vec = Rhino.Geometry.Vector3d(up_tuple[0], up_tuple[1], up_tuple[2])
                up_vec.Unitize()

                if is_parallel:
                    vp.ChangeToParallelProjection(True)
                else:
                    vp.ChangeToPerspectiveProjection(True, 35.0)

                cam_loc = center - direction * dist
                vp.SetCameraLocations(center, cam_loc)
                vp.CameraUp = up_vec
                vp.ZoomBoundingBox(bbox)
                view.Redraw()

                bmp = vc.CaptureToBitmap(view)
                if bmp is None:
                    raise RuntimeError("ViewCapture.CaptureToBitmap returned None for '{}'.".format(key))

                if is_multi_mode:
                    fname = "{}_{}_{}.png".format(prefix, mode_tag, key)
                else:
                    fname = "{}_{}.png".format(prefix, key)
                out_path = os.path.join(output_dir, fname)
                bmp.Save(out_path, System.Drawing.Imaging.ImageFormat.Png)
                bmp.Dispose()
                captured.append({"view": key, "display_mode": mode_name, "path": out_path})

    finally:
        if orig_parallel:
            vp.ChangeToParallelProjection(True)
        else:
            vp.ChangeToPerspectiveProjection(True, 35.0)
        vp.SetCameraLocations(orig_target, orig_loc)
        vp.CameraUp = orig_up
        if orig_mode is not None:
            vp.DisplayMode = orig_mode
        view.Redraw()

    return {
        "ok": True,
        "units": str(doc.ModelUnitSystem),
        "display_mode": display_mode,
        "bbox": {
            "min": [round(bbox.Min.X, 4), round(bbox.Min.Y, 4), round(bbox.Min.Z, 4)],
            "max": [round(bbox.Max.X, 4), round(bbox.Max.Y, 4), round(bbox.Max.Z, 4)],
        },
        "captures": captured,
    }
