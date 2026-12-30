#!/usr/bin/env python3
"""
Turn the data file written by assembly.py into something to look at:

    model_viewer.html            interactive: orbit, explode, section, measure
    model_exploded_preview.png   assembled next to exploded, parts numbered
    model_sections_preview.png   one cut per section plane

Usage:
    python3 render_assembly.py model.assembly.json
    python3 render_assembly.py model.assembly.json --section x=205 --section z=12
    python3 render_assembly.py model.assembly.json --html-only   # no OpenGL needed

`run_cadquery_model.py --preview` does this for every assembly a script
writes, and makes the page for models without one straight from their STL.
The page is a single file with three.js inlined, so it opens offline.
"""
import argparse
import base64
import html
import json
import math
import os
import re
import sys

import numpy as np
import trimesh

from assembly import PALETTE, SUFFIX
from mesh_io import clean_mesh

HERE = os.path.dirname(os.path.abspath(__file__))
THREE = os.path.join(HERE, "vendor", "three")


def load_assembly(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def single_part(tm, title):
    """The data of an assembly with one part, from a mesh, for write_html."""
    return {"title": title, "sections": [], "parts": [{
        "name": title, "color": PALETTE[0], "offset": [0, 0, 0],
        "positions": base64.b64encode(tm.vertices.astype("<f4").tobytes()).decode(),
        "indices": base64.b64encode(tm.faces.astype("<u4").tobytes()).decode()}]}


def part_meshes(data):
    """A trimesh for each part, in the assembled position."""
    meshes = []
    for part in data["parts"]:
        points = np.frombuffer(base64.b64decode(part["positions"]), "<f4")
        faces = np.frombuffer(base64.b64decode(part["indices"]), "<u4")
        meshes.append(clean_mesh(trimesh.Trimesh(
            points.reshape(-1, 3), faces.reshape(-1, 3))))
    return meshes


# ---------------------------------------------------------------------------
# HTML viewer
# ---------------------------------------------------------------------------

def _module_url(name):
    with open(os.path.join(THREE, name), "rb") as f:
        source = f.read()
    # A data: URL has no folder to resolve a relative import against.
    source = source.replace(b'"./three.core.min.js"', b'"three-core"')
    return "data:text/javascript;base64," + base64.b64encode(source).decode()


def write_html(data, output_path):
    """Write the viewer page: the template, three.js and the parts in one file."""
    with open(os.path.join(HERE, "assembly_viewer.html"), encoding="utf-8") as f:
        template = f.read()
    imports = {"imports": {
        "three-core": _module_url("three.core.min.js"),
        "three": _module_url("three.module.min.js"),
        "orbit-controls": _module_url("OrbitControls.js"),
    }}
    values = {
        "TITLE": html.escape(data["title"]),
        "IMPORTS": json.dumps(imports),
        # "<" would let a part name such as "</script>" end the data block.
        "ASSEMBLY": json.dumps(data).replace("<", "\\u003c"),
    }
    page = re.sub("__(TITLE|IMPORTS|ASSEMBLY)__",
                  lambda match: values[match[1]], template)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(page)
    return output_path


# ---------------------------------------------------------------------------
# PNG sheets (preview.py needs OpenGL, so it is imported only here)
# ---------------------------------------------------------------------------

PANEL = 900  # px, width and height of one view
OVERLAP = (225, 20, 20)  # where a section shows two parts in the same place


def _rgb(hex_color):
    return [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _bounds(meshes):
    corners = np.concatenate([tm.bounds for tm in meshes])
    return np.array([corners.min(axis=0), corners.max(axis=0)])


def _sheet(data, meshes, panels, output_path, note=None):
    """Lay out [(caption, image)] above the numbered part list.

    At most three to a row: a wider sheet is scaled down when Claude opens
    it, until small gaps disappear.
    """
    import preview
    from PIL import Image, ImageDraw
    gap, header, row = 6, 80, 30
    columns = 2 if len(panels) == 4 else min(len(panels), 3)
    lines = -(-len(panels) // columns)
    width = PANEL * columns + gap * (columns - 1)
    line_h = PANEL + 40                          # a panel and the next caption
    bottom = header + line_h * (lines - 1) + PANEL
    canvas = Image.new(
        "RGB", (width, bottom + 20 + row * len(meshes)), "white")
    draw = ImageDraw.Draw(canvas)
    font = preview.get_font(20)
    draw.text((width // 2, 10), data["title"], fill="black",
              font=preview.get_font(26), anchor="mt")
    for i, (caption, image) in enumerate(panels):
        x = i % columns * (PANEL + gap)
        y = header + i // columns * line_h
        canvas.paste(image, (x, y))
        draw.text((x + PANEL // 2, y - 14), caption, fill="#444444",
                  font=font, anchor="ms")
    for i, (part, tm) in enumerate(zip(data["parts"], meshes)):
        y = bottom + 12 + row * i
        draw.rectangle((16, y, 36, y + 20), fill=part["color"])
        size = " x ".join(f"{v:.1f}" for v in tm.extents)
        draw.text((48, y + 10), f"{i + 1}  {part['name']}  ({size} mm)",
                  fill="#333333", font=font, anchor="lm")
    if note:
        text, color = note
        draw.text((width - 16, bottom + 22), text, fill=color,
                  font=font, anchor="rm")
    canvas.save(output_path)
    return output_path


def render_exploded(data, output_path):
    """Assembled and exploded views side by side, each part numbered."""
    import preview
    from PIL import ImageDraw
    meshes = part_meshes(data)
    colors = [_rgb(part["color"]) for part in data["parts"]]
    panels = []
    for caption, amount in (("Assembled", 0), ("Exploded", 1)):
        moved = []
        for part, tm in zip(data["parts"], meshes):
            tm = tm.copy()
            tm.apply_translation(np.array(part["offset"]) * amount)
            moved.append(tm)
        image, project = preview.render_meshes(
            list(zip(moved, colors)),
            _bounds(moved), *preview.ISO_VIEW, PANEL, PANEL)
        if amount:
            draw = ImageDraw.Draw(image)
            for i, tm in enumerate(moved):
                x, y = project(tm.bounds.mean(axis=0))
                draw.ellipse((x - 17, y - 17, x + 17, y + 17),
                             fill="white", outline="#222222", width=2)
                draw.text((x, y), str(i + 1), fill="#222222",
                          font=preview.get_font(20), anchor="mm")
        panels.append((caption, image))
    return _sheet(data, meshes, panels, output_path)


# For each axis: the normal pointing into the half that stays, and the camera
# (elevation, azimuth) that looks straight at the cut.
_CUTS = {"x": ([-1, 0, 0], (0, 0)),
         "y": ([0, 1, 0], (0, -90)),
         "z": ([0, 0, -1], (90, -90))}


def _cut(meshes, colors, axis, position):
    """Cut every part.

    Returns (what stays, as (mesh, color); one (segments, normals) outline per part).
    """
    normal = np.array(_CUTS[axis][0], dtype=float)
    # A hair into the half that stays: a plane lying exactly on a face of the
    # part has no well-defined outline.
    origin = np.array([position if a == axis else 0.0 for a in "xyz"]) + normal * 1e-3
    behind, outlines = [], []
    for tm, color in zip(meshes, colors):
        segments, faces = trimesh.intersections.mesh_plane(
            tm, normal, origin, return_faces=True)
        outlines.append((segments, tm.face_normals[faces]))
        # Not slice_mesh_plane: it needs shapely, even without a cap.
        vertices, faces, _ = trimesh.intersections.slice_faces_plane(
            tm.vertices, tm.faces, normal, origin)
        if len(faces):
            half = trimesh.Trimesh(vertices, faces, process=False)
            half.merge_vertices()  # or each cut triangle gets its own outline
            behind.append((half, np.array(color) * 0.45 + 0.35))
    return behind, outlines


def _fill(segments, entering, size):
    """Mask of the pixels inside a closed outline, given as pixel segments.

    `entering` says, per segment, whether going right across it enters the
    material. Counting entries minus exits, instead of every crossing, keeps
    the overlap of two solids in one part filled.
    """
    steps = np.zeros((size, size + 1), dtype=int)
    for ((x0, y0), (x1, y1)), enters in zip(segments, entering):
        if y0 > y1:
            x0, y0, x1, y1 = x1, y1, x0, y0
        rows = np.arange(max(math.ceil(y0), 0), min(math.ceil(y1), size))
        if len(rows):
            crossing = x0 + (rows - y0) * (x1 - x0) / (y1 - y0)
            columns = np.clip(np.ceil(crossing), 0, size).astype(int)
            np.add.at(steps, (rows, columns), 1 if enters else -1)
    return np.cumsum(steps, axis=1)[:, :size] > 0


def _render_section(meshes, colors, axis, position):
    """Look straight at one cut.

    Returns (image, None) when the plane cuts no part, or else (image, dict):
    `size` is the width and height of the cut, `overlap` whether parts overlap
    in it, and `resolution` the narrowest overlap in mm that it can show.
    """
    import preview
    from PIL import Image
    from scipy.ndimage import binary_erosion  # cadquery depends on scipy
    camera = _CUTS[axis][1]
    behind, outlines = _cut(meshes, colors, axis, position)
    points = np.concatenate([o[0] for o in outlines]).reshape(-1, 3)
    if len(points) == 0:  # a gap between parts: show what lies behind it
        image, _ = preview.render_meshes(
            behind, _bounds(meshes), *camera, PANEL, PANEL)
        return image, None
    low, high = points.min(axis=0), points.max(axis=0)
    image, project = preview.render_meshes(
        behind, np.array([low, high]), *camera, PANEL, PANEL)

    # Nothing stands between the camera and the cut, so the cut faces go on
    # top of the image. Drawing them in 3D would need a triangulation library.
    right = preview._rotation_matrix(*camera)[:3, 0]
    pixels = np.array(image.convert("RGB"))
    count = np.zeros(pixels.shape[:2], dtype=int)
    for color, (segments, normals) in zip(colors, outlines):
        mask = _fill([[project(p) for p in line] for line in segments],
                     normals @ right < 0, PANEL)
        pixels[mask] = np.array(color) * 255
        pixels[mask & ~binary_erosion(mask)] = 30  # outline
        count += mask
    # Contact between parts can overlap by a pixel, from rounding and from
    # curves cut into short lines. Anything wider is a collision.
    overlap = binary_erosion(count > 1)
    pixels[overlap] = OVERLAP
    mm_per_pixel = np.linalg.norm(high - low) / math.dist(project(low), project(high))
    return Image.fromarray(pixels), {
        "size": [v for a, v in zip("xyz", high - low) if a != axis],
        "overlap": bool(overlap.any()),
        "resolution": 3 * mm_per_pixel,
    }


def render_sections(data, output_path):
    """One panel per section plane, looking straight at the cut.

    Returns None, and writes nothing, when the assembly asks for no sections.
    """
    if not data["sections"]:
        return None
    meshes = part_meshes(data)
    colors = [_rgb(part["color"]) for part in data["parts"]]
    panels, cuts = [], []
    for axis, position in data["sections"]:
        image, cut = _render_section(meshes, colors, axis, position)
        detail = "cuts no part"
        if cut:
            cuts.append(cut)
            detail = "{:.1f} x {:.1f} mm".format(*cut["size"])
        panels.append((f"Section {axis} = {position:g} mm  ({detail})", image))
    note = None
    if any(cut["overlap"] for cut in cuts):
        note = ("Red: parts overlap", OVERLAP)
    elif cuts:
        widest = max(cut["resolution"] for cut in cuts)
        note = (f"No overlap over {widest:.1f} mm in these cuts", "#666666")
    return _sheet(data, meshes, panels, output_path, note)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def output_paths(path):
    base = path[:-len(SUFFIX)] if path.endswith(SUFFIX) else os.path.splitext(path)[0]
    return {"viewer": base + "_viewer.html",
            "exploded": base + "_exploded_preview.png",
            "sections": base + "_sections_preview.png"}


def _parse_section(text):
    axis, _, position = text.partition("=")
    try:
        if axis not in _CUTS:
            raise ValueError
        return axis, float(position)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected x=MM, y=MM or z=MM, not {text!r}") from None


def main():
    parser = argparse.ArgumentParser(
        description="Render an .assembly.json file to an HTML viewer and PNGs")
    parser.add_argument("assembly", help="File written by assembly.export_assembly")
    parser.add_argument("--section", action="append", type=_parse_section,
                        metavar="AXIS=MM",
                        help="Only cut here, to a PNG of its own "
                             "(repeatable), e.g. x=205")
    parser.add_argument("--html-only", action="store_true",
                        help="Skip the PNG sheets, which need OpenGL")
    args = parser.parse_args()
    if args.section and args.html_only:
        parser.error("--section makes a PNG, which --html-only skips")

    try:
        data = load_assembly(args.assembly)
        paths = output_paths(args.assembly)
        if args.section:
            data["sections"] = args.section
            planes = "_".join(f"{axis}{mm:g}" for axis, mm in args.section)
            print(render_sections(data, paths["sections"].replace(
                "_sections_preview.png", f"_section_{planes}_preview.png")))
            return
        print(write_html(data, paths["viewer"]))
        if not args.html_only:
            print(render_exploded(data, paths["exploded"]))
            if render_sections(data, paths["sections"]):
                print(paths["sections"])
    except (OSError, ValueError, KeyError, RuntimeError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
