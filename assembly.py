"""Export a CadQuery assembly for the viewer (parts that go together).

Declare the parts in their assembled position with CadQuery's own
cq.Assembly, then write one data file:

    from assembly import export_assembly
    asm = cq.Assembly(name="Sensor box")
    asm.add(box, name="box")
    asm.add(lid, name="lid", loc=cq.Location((0, 0, box_h)))
    export_assembly(asm, "sensor_box.assembly.json",
                    explode={"lid": (0, 0, 40)}, sections=[("x", 0)])

`run_cadquery_model.py --preview` turns that file into an HTML viewer and
two PNG sheets. Still export each part to its own STL for printing.

Vendored like mating.py: copy it next to the model script.
"""
import base64
import json
import os
import sys
import uuid
from array import array

SUFFIX = ".assembly.json"

# Used for parts without a color, so touching parts can be told apart.
PALETTE = ["#5b8def", "#f2a03d", "#4cb782", "#d9628b",
           "#8f7ee0", "#3fb3c4", "#c9a227", "#9a7b6b"]


def _is_unnamed(name):
    """CadQuery gives assemblies and parts without a name a UUID."""
    try:
        uuid.UUID(name)
    except ValueError:
        return False
    return True


def _part_name(path, root, index):
    """Turn "root/sub/part" into "sub/part", without generated names."""
    # `root` may itself contain a slash, as in "Box w/ lid".
    *groups, name = path.removeprefix(root + "/").split("/")
    if _is_unnamed(name):
        name = f"part {index + 1}"
    return "/".join([g for g in groups if not _is_unnamed(g)] + [name])


def _pack(typecode, values):
    data = array(typecode, values)
    if sys.byteorder == "big":
        data.byteswap()
    return base64.b64encode(data.tobytes()).decode("ascii")


def _bounds(points):
    axes = list(zip(*points))
    return [min(a) for a in axes], [max(a) for a in axes]


def _auto_offset(bounds, whole):
    """Move a part away from the middle of the assembly, along the axis where
    it is the most off-center. Parts that start further out move further, so
    a stack stays in order.
    """
    shifts = [(bounds[0][i] + bounds[1][i] - whole[0][i] - whole[1][i]) / 2
              for i in range(3)]
    sizes = [max(whole[1][i] - whole[0][i], 1e-9) for i in range(3)]
    axis = max(range(3), key=lambda i: abs(shifts[i]) / sizes[i])
    return [s if i == axis else 0.0 for i, s in enumerate(shifts)]


def _default_sections(bounds, whole):
    """The middle of each axis, or of the largest part if that hits a gap."""
    def middle(b, i):
        return (b[0][i] + b[1][i]) / 2

    sections = []
    for i, axis in enumerate("xyz"):
        position = middle(whole, i)
        if not any(b[0][i] < position < b[1][i] for b in bounds):
            position = middle(max(bounds, key=lambda b: b[1][i] - b[0][i]), i)
        sections.append((axis, position))
    return sections


def export_assembly(assy, path, explode=None, sections=None, title=None,
                    tolerance=0.05, angular_tolerance=0.2):
    """Write `assy` to `path`, which must end in ".assembly.json".

    explode:  {part name: (dx, dy, dz)}, how far each part moves in the
              exploded view, in mm. The name of a sub-assembly moves all its
              parts. When omitted, parts move away from the middle; when
              given, parts not listed stay in place.
    sections: [(axis, position)] planes to cut at, such as ("x", 200). Pick
              the ones that cross a joint. Default: the middle of each axis;
              [] for no section sheet.
    title:    default: the name of the assembly, or else of the file.
    """
    if not str(path).endswith(SUFFIX):
        raise ValueError(f"assembly path must end in {SUFFIX}: {path}")

    parts, bounds = [], []
    for shape, full_name, loc, color in assy:
        # A copy, because OCC keeps the mesh on the shape: a later STL export
        # of the part would reuse this coarser one.
        points, triangles = shape.copy().moved(loc).tessellate(
            tolerance, angular_tolerance)
        if not triangles:
            continue
        points = [p.toTuple() for p in points]
        index = len(parts)
        bounds.append(_bounds(points))
        rgb = color.toTuple()[:3] if color else None
        parts.append({
            "name": _part_name(full_name, assy.name, index),
            "color": ("#" + "".join(f"{round(c * 255):02x}" for c in rgb)
                      if rgb else PALETTE[index % len(PALETTE)]),
            "positions": _pack("f", (c for p in points for c in p)),
            "indices": _pack("I", (i for t in triangles for i in t)),
        })
    if not parts:
        raise ValueError("the assembly has no solid parts")

    whole = _bounds([p for b in bounds for p in b])
    if explode is None:
        for part, b in zip(parts, bounds):
            part["offset"] = _auto_offset(b, whole)
        stuck = [p["name"] for p in parts if not any(p["offset"])]
        if len(stuck) > 1:
            print(f"Exploded view leaves {', '.join(stuck)} together: they "
                  "share a center. Pass explode= to separate them.",
                  file=sys.stderr)
    else:
        used = set()
        for part in parts:
            part["offset"] = [0.0, 0.0, 0.0]
            for name, offset in explode.items():
                if part["name"] == name or part["name"].startswith(name + "/"):
                    used.add(name)
                    part["offset"] = [a + float(b) for a, b
                                      in zip(part["offset"], offset)]
        unknown = set(explode) - used
        if unknown:
            raise ValueError(f"explode names no part: {sorted(unknown)}; "
                             f"parts are {[p['name'] for p in parts]}")

    if sections is None:
        sections = _default_sections(bounds, whole)
    for axis, position in sections:
        if axis not in ("x", "y", "z"):
            raise ValueError(f"section axis must be x, y or z, not {axis!r}")
        i = "xyz".index(axis)
        if not whole[0][i] < position < whole[1][i]:
            raise ValueError(
                f"section {axis}={position} misses the assembly, which spans "
                f"{whole[0][i]:.1f} to {whole[1][i]:.1f}")

    if title is None and not _is_unnamed(assy.name):
        title = assy.name
    if title is None:
        title = os.path.basename(str(path))[:-len(SUFFIX)]
        title = title.replace("_", " ").capitalize()
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"title": title, "parts": parts,
                   "sections": [[a, float(p)] for a, p in sections]}, f)
