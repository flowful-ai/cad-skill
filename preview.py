#!/usr/bin/env python3
"""
Render preview images of a CadQuery model for visual inspection.

Usage:
    python3 preview.py model.stl [output.png]
    python3 preview.py model.stl --views multi       # 6-view technical sheet
    python3 preview.py model.stl --views iso          # single isometric
    python3 preview.py model.stl --resolution 800     # higher-res per view

Dependencies:
    pip install trimesh vtk Pillow
"""
import sys
import os
import argparse
import math
import numpy as np

import trimesh
from PIL import Image, ImageDraw, ImageFont
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401  registers the OpenGL backend
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from vtkmodules.vtkCommonCore import vtkObject, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals
from vtkmodules.vtkFiltersHybrid import vtkPolyDataSilhouette
from vtkmodules.vtkRenderingCore import (
    vtkActor, vtkLight, vtkPolyDataMapper, vtkRenderer, vtkRenderWindow,
    vtkWindowToImageFilter)
from vtkmodules.vtkRenderingOpenGL2 import vtkRenderStepsPass, vtkSSAOPass

from mesh_io import estimate_mass, load_mesh  # load_mesh re-exported: preview's public surface for mesh loading

# Without a display, VTK warns about every backend it tries before one works.
vtkObject.GlobalWarningDisplayOff()


# ---------------------------------------------------------------------------
# Scene + camera helpers
# ---------------------------------------------------------------------------

def _rotation_matrix(elev_deg, azim_deg):
    """Build a camera-pose matrix from elevation and azimuth (degrees).

    Convention:
        azim  = rotation around Z (world up)
        elev  = rotation above the XY plane
    Returns a 4x4 camera pose (-Z forward, +Y up).
    """
    elev = math.radians(elev_deg)
    azim = math.radians(azim_deg)

    # Camera position on a unit sphere
    cx = math.cos(elev) * math.cos(azim)
    cy = math.cos(elev) * math.sin(azim)
    cz = math.sin(elev)
    eye = np.array([cx, cy, cz])

    # Look-at
    target = np.array([0.0, 0.0, 0.0])
    up = np.array([0.0, 0.0, 1.0])

    forward = target - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, up)
    if np.linalg.norm(right) < 1e-6:
        # Degenerate case (looking straight down/up)
        up = np.array([0.0, 1.0, 0.0])
        right = np.cross(forward, up)
    right /= np.linalg.norm(right)
    cam_up = np.cross(right, forward)

    # Camera matrix (-Z forward)
    pose = np.eye(4)
    pose[0:3, 0] = right
    pose[0:3, 1] = cam_up
    pose[0:3, 2] = -forward
    pose[0:3, 3] = eye
    return pose


def _nice_spacing(extent):
    """Pick a human-friendly grid spacing that gives ~8-12 lines."""
    target = extent / 10
    for s in [1, 2, 5, 10, 20, 50, 100, 200]:
        if s >= target:
            return s
    return 200


def _build_grid(bounds):
    """Create a ground-plane grid mesh at the bottom of the object.

    Returns (ground_plane_trimesh, grid_lines_trimesh).
    """
    z_floor = bounds[0][2]
    cx, cy = (bounds[0][:2] + bounds[1][:2]) / 2

    extent = max(bounds[1][0] - bounds[0][0], bounds[1][1] - bounds[0][1])
    spacing = _nice_spacing(extent)
    pad = extent * 0.5

    # Snap grid bounds to spacing multiples
    x0 = math.floor((cx - extent / 2 - pad) / spacing) * spacing
    x1 = math.ceil((cx + extent / 2 + pad) / spacing) * spacing
    y0 = math.floor((cy - extent / 2 - pad) / spacing) * spacing
    y1 = math.ceil((cy + extent / 2 + pad) / spacing) * spacing

    lw = spacing * 0.015  # line half-width

    # --- Ground plane (slightly below grid lines to avoid z-fighting) ---
    ground = trimesh.creation.box(
        extents=[x1 - x0, y1 - y0, 0.01],
        transform=trimesh.transformations.translation_matrix(
            [(x0 + x1) / 2, (y0 + y1) / 2, z_floor - 0.02]
        ),
    )

    # --- Grid lines as thin quads at z_floor ---
    verts = []
    faces = []

    def _add_quad(v0, v1, v2, v3):
        n = len(verts)
        verts.extend([v0, v1, v2, v3])
        faces.extend([[n, n + 1, n + 2], [n, n + 2, n + 3]])

    # Lines parallel to X axis (one per Y tick)
    y = y0
    while y <= y1 + 0.001:
        _add_quad(
            [x0, y - lw, z_floor], [x1, y - lw, z_floor],
            [x1, y + lw, z_floor], [x0, y + lw, z_floor],
        )
        y += spacing

    # Lines parallel to Y axis (one per X tick)
    x = x0
    while x <= x1 + 0.001:
        _add_quad(
            [x - lw, y0, z_floor], [x + lw, y0, z_floor],
            [x + lw, y1, z_floor], [x - lw, y1, z_floor],
        )
        x += spacing

    grid_lines = trimesh.Trimesh(
        vertices=np.array(verts), faces=np.array(faces)
    )
    return ground, grid_lines


MODEL_COLOR = (0.42, 0.62, 0.92)  # medium blue
_BACKGROUND = (0.90, 0.90, 0.92)
_FEATURE_ANGLE = 30  # degrees; a sharper corner is an edge, not a curve
_MAX_LINE_SHIFT = 0.3  # mm, less than the thinnest wall a printer makes


def _polydata(tm):
    """A trimesh as VTK polydata."""
    points = vtkPoints()
    points.SetData(numpy_to_vtk(np.asarray(tm.vertices, dtype=np.float64), deep=True))
    cells = vtkCellArray()
    cells.SetData(3, numpy_to_vtkIdTypeArray(
        np.asarray(tm.faces, dtype=np.int64).ravel(), deep=True))
    data = vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    return data


def _add_part(renderer, tm, color):
    """Add a mesh, with flat faces kept flat and its edges drawn."""
    data = _polydata(tm)
    normals = vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.SetFeatureAngle(_FEATURE_ANGLE)
    mapper = vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())
    actor = vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(color)
    actor.GetProperty().SetAmbient(0.4)
    actor.GetProperty().SetDiffuse(0.8)
    renderer.AddActor(actor)

    # Sharp edges, open edges, and the outline of curved surfaces
    edges = vtkPolyDataSilhouette()
    edges.SetInputData(data)
    edges.SetCamera(renderer.GetActiveCamera())
    edges.SetFeatureAngle(_FEATURE_ANGLE)
    edges.BorderEdgesOn()
    mapper = vtkPolyDataMapper()
    mapper.SetInputConnection(edges.GetOutputPort())
    actor = vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(0.12, 0.13, 0.16)
    actor.GetProperty().SetLineWidth(1.2 * _OVERSAMPLE)
    actor.GetProperty().LightingOff()
    # Bring the lines a little closer to the eye, so that the faces they lie on
    # do not half bury them. Scaling about the eye leaves them in place on
    # screen. More than a wall's thickness would show what is behind the wall.
    camera = renderer.GetActiveCamera()
    actor.SetOrigin(camera.GetPosition())
    actor.SetScale(1 - min(0.001, _MAX_LINE_SHIFT / camera.GetDistance()))
    renderer.AddActor(actor)


def _add_ground(renderer, bounds):
    for tm, shade in zip(_build_grid(bounds), (0.80, 0.70)):
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(_polydata(tm))
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(shade, shade, shade + 0.02)
        actor.GetProperty().LightingOff()
        renderer.AddActor(actor)


def _add_lights(renderer):
    """Lights that move with the camera, so that no view is in shadow and
    faces at different angles get different shades."""
    renderer.AutomaticLightCreationOff()
    for position, intensity in (((-0.5, 0.8, 1), 0.75), ((1, -0.2, 0.8), 0.4)):
        light = vtkLight()
        light.SetLightTypeToCameraLight()
        light.SetPosition(position)
        light.SetIntensity(intensity)
        renderer.AddLight(light)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

DEFAULT_VIEW_SIZE = 600  # width/height of each sub-view (multi-view)
_SINGLE_WIDTH = 900      # single isometric view defaults
_SINGLE_HEIGHT = 750


_OVERSAMPLE = 2          # render larger, then shrink, for smooth edges


YFOV = math.radians(35)
ISO_VIEW = (25, -60)  # elevation, azimuth


def _camera_pose(radius, center, elev, azim):
    """Pose of a camera that frames a sphere of `radius` around `center`."""
    distance = radius / math.sin(YFOV / 2) * 1.15  # slight padding
    pose = _rotation_matrix(elev, azim)
    pose[0:3, 3] = center + pose[0:3, 2] * distance
    return pose


def _open_window(width, height):
    """An offscreen VTK window. Raises RuntimeError without a graphics driver."""
    window = vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetSize(width, height)
    # Without a driver VTK falls back to OSMesa, and if that is missing too,
    # rendering kills the Python process. So check first.
    window.Initialize()
    if window.IsA("vtkOSOpenGLRenderWindow") and not window.IsCurrent():
        raise RuntimeError(
            "Rendering failed: no OpenGL driver found. On Linux without a GPU, "
            "install the software one: apt install libegl1 libgl1-mesa-dri. "
            "On Windows, install the graphics driver.")
    return window


def render_meshes(parts, bounds, elev, azim, width=DEFAULT_VIEW_SIZE,
                  height=DEFAULT_VIEW_SIZE, include_ground=False):
    """Render [(trimesh, (r, g, b))], framed on `bounds` (min and max corner).

    Returns a PIL Image and a function from a 3D point to its pixel, for
    drawing on top of the image.
    """
    radius = np.linalg.norm(bounds[1] - bounds[0]) / 2
    center = (bounds[0] + bounds[1]) / 2
    pose = _camera_pose(radius, center, elev, azim)

    window = _open_window(width * _OVERSAMPLE, height * _OVERSAMPLE)
    renderer = vtkRenderer()
    renderer.SetBackground(_BACKGROUND)
    window.AddRenderer(renderer)
    camera = renderer.GetActiveCamera()
    camera.SetPosition(pose[:3, 3])
    camera.SetFocalPoint(center)
    camera.SetViewUp(pose[:3, 1])
    camera.SetViewAngle(math.degrees(YFOV))
    _add_lights(renderer)
    for tm, color in parts:
        _add_part(renderer, tm, color)
    if include_ground:
        _add_ground(renderer, bounds)
    renderer.ResetCameraClippingRange()

    # Darken inside corners and pockets, which shows depth
    occlusion = vtkSSAOPass()
    occlusion.SetRadius(radius * 0.15)
    occlusion.SetBias(radius * 0.002)
    occlusion.SetKernelSize(128)
    occlusion.BlurOn()
    occlusion.SetDelegatePass(vtkRenderStepsPass())
    renderer.SetPass(occlusion)

    window.Render()
    grab = vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    grab.Update()
    pixels = vtk_to_numpy(grab.GetOutput().GetPointData().GetScalars())
    pixels = pixels.reshape(height * _OVERSAMPLE, width * _OVERSAMPLE, 3)[::-1]
    image = Image.fromarray(pixels.copy()).resize((width, height), Image.LANCZOS)
    window.Finalize()

    to_camera = np.linalg.inv(pose)
    focal = height / 2 / math.tan(YFOV / 2)

    def project(point):
        x, y, z, _ = to_camera @ [*point, 1.0]
        return width / 2 + focal * x / -z, height / 2 - focal * y / -z

    return image, project


def render_view(tm, elev, azim, width=DEFAULT_VIEW_SIZE, height=DEFAULT_VIEW_SIZE):
    """Render the mesh from a specific angle. Returns a PIL Image."""
    # No ground from below, where it would hide the model
    img, _ = render_meshes([(tm, MODEL_COLOR)], tm.bounds, elev, azim,
                           width, height, include_ground=elev >= 0)
    return img


def get_font(size=14):
    """Try to load a nice sans-serif font, falling back to PIL default."""
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSText.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def title_from_path(path):
    """"cat_flap_cover.stl" -> "Cat Flap Cover"."""
    return os.path.splitext(os.path.basename(path))[0].replace("_", " ").title()


def _info_lines(tm):
    """Two-line footer with dimensions, volume, triangle count, and status."""
    tm.fix_normals()  # triangles facing the wrong way would subtract volume
    extents = tm.bounding_box.extents
    line1 = f"Bounding box: {extents[0]:.1f} x {extents[1]:.1f} x {extents[2]:.1f} mm"
    try:
        vol = abs(tm.volume)
        line1 += f"  |  Volume: {vol/1000:.1f} cm\u00b3"
    except Exception:
        pass

    line2 = f"Triangles: {len(tm.faces):,}"
    line2 += f"  |  {'Watertight' if tm.is_watertight else 'NOT watertight'}"
    try:
        line2 += f"  |  PLA ~{estimate_mass(tm):.0f} g (2 walls, 15% infill)"
    except Exception:
        pass
    return line1, line2


def render_single(tm, output_path, title="Model Preview", width=_SINGLE_WIDTH, height=_SINGLE_HEIGHT):
    """Render a single isometric view with title and footer."""
    img = render_view(tm, *ISO_VIEW, width=width, height=height)

    # Add title + footer
    canvas = Image.new("RGB", (img.width, img.height + 100), "white")
    canvas.paste(img, (0, 40))
    draw = ImageDraw.Draw(canvas)

    title_font = get_font(20)
    info_font = get_font(13)
    line1, line2 = _info_lines(tm)

    draw.text((canvas.width // 2, 10), title, fill="black", font=title_font, anchor="mt")
    draw.text((canvas.width // 2, canvas.height - 30), line1,
              fill="gray", font=info_font, anchor="mb")
    draw.text((canvas.width // 2, canvas.height - 10), line2,
              fill="gray", font=info_font, anchor="mb")

    canvas.save(output_path)
    return output_path


def render_multi_view(tm, output_path, title="Model Preview", subtitle=None, view_size=DEFAULT_VIEW_SIZE):
    """Render 6-view technical preview in a 3x2 grid.

    Views: isometric, front, right (top row), back-iso, top, bottom (bottom row).
    """
    views = [
        (*ISO_VIEW, "Isometric"),
        (5,   -90, "Front (Y-)"),
        (5,     0, "Right (X+)"),
        (25,  120, "Back Isometric"),
        (90,  -90, "Top (Z+)"),
        (-90, -90, "Bottom (Z-)"),
    ]

    images = [(render_view(tm, elev, azim, view_size, view_size), label)
              for elev, azim, label in views]

    # Compose 3x2 grid
    cols = 3
    rows = 2
    gap = 4
    header_h = 40 + (20 if subtitle else 0)
    footer_h = 55
    label_h = 24
    w = view_size * cols + gap * (cols - 1)
    h = view_size * rows + gap * (rows - 1) + header_h + footer_h + label_h * rows

    canvas = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(canvas)

    title_font = get_font(20)
    subtitle_font = get_font(14)
    label_font = get_font(14)
    info_font = get_font(13)

    # Title + optional subtitle
    draw.text((w // 2, 12), title, fill="black", font=title_font, anchor="mt")
    if subtitle:
        draw.text((w // 2, 34), subtitle, fill="#666666", font=subtitle_font, anchor="mt")

    for idx, (img, label) in enumerate(images):
        col = idx % cols
        row = idx // cols
        px = col * (view_size + gap)
        py = header_h + label_h + row * (view_size + gap + label_h)
        canvas.paste(img, (px, py))
        draw.text((px + view_size // 2, py - 4), label,
                  fill="#444444", font=label_font, anchor="mb")

    # Footer (two lines)
    line1, line2 = _info_lines(tm)
    draw.text((w // 2, h - 30), line1, fill="gray", font=info_font, anchor="mb")
    draw.text((w // 2, h - 10), line2, fill="gray", font=info_font, anchor="mb")

    canvas.save(output_path)
    return output_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Preview a 3D model STL file")
    parser.add_argument("stl_file", help="Path to STL file")
    parser.add_argument("output", nargs="?", default=None,
                        help="Output PNG path (default: <stl_name>_preview.png)")
    parser.add_argument("--views", choices=["iso", "multi"], default="multi",
                        help="View mode: iso (single) or multi (6-view)")
    parser.add_argument("--title", default=None, help="Title for the preview")
    parser.add_argument("--resolution", type=int, default=DEFAULT_VIEW_SIZE,
                        help=f"Pixels per view (default: {DEFAULT_VIEW_SIZE})")
    parser.add_argument("--subtitle", default=None,
                        help="Subtitle shown below the title (e.g. model description or usage)")
    parser.add_argument("--strict", action="store_true",
                        help="Fail with exit code 2 if the mesh is not watertight")
    args = parser.parse_args()

    if args.output is None:
        base = os.path.splitext(args.stl_file)[0]
        args.output = f"{base}_preview.png"

    if args.title is None:
        args.title = title_from_path(args.stl_file)

    try:
        tm = load_mesh(args.stl_file)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    extents = tm.bounding_box.extents
    print(f"Model: {args.stl_file}")
    print(f"Bounding box: {extents[0]:.1f} x {extents[1]:.1f} x {extents[2]:.1f} mm")
    print(f"Triangles: {len(tm.faces)}")

    if tm.is_watertight:
        print("Mesh: watertight (good)")
    else:
        print("WARNING: Mesh is NOT watertight. May cause slicing issues.",
              file=sys.stderr)
        if args.strict:
            print("ERROR: --strict set, aborting before render.",
                  file=sys.stderr)
            sys.exit(2)

    if args.views == "multi":
        render_multi_view(tm, args.output, args.title, subtitle=args.subtitle,
                          view_size=args.resolution)
    else:
        scale = args.resolution / DEFAULT_VIEW_SIZE
        render_single(tm, args.output, args.title,
                      width=int(_SINGLE_WIDTH * scale), height=int(_SINGLE_HEIGHT * scale))

    print(f"Preview saved: {args.output} ({os.path.getsize(args.output)} bytes)")


if __name__ == "__main__":
    main()
