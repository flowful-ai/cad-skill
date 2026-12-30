"""Box with a lid that clicks shut, both printed without supports.

Print: box upright, lid upside down (its top on the bed), as exported.
A slot in the lid frees a strip along each long side. The strip is held at both
ends and bends sideways, along its layers, when the ridge below it passes the
wall. An upright hook would bend across its layers and snap off.
"""
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from assembly import export_assembly
from mating import check_mating, check_motion

# ============================================================
# PARAMETERS (mm)
# ============================================================
width, depth, height = 80.0, 45.0, 22.0    # outside, without the lid
wall = 2.0
floor_t = 1.6
corner_r = 4.0
lid_t = 2.0
bed_chamfer = 0.5

fit = 0.15          # lid lip to wall, per side
hook = 0.5          # height of the ridge, 45 degrees on both sides so it reopens
lip_t = 1.6
lip_h = 5.0
lip_w = 14.0        # does not bend, so keep it short
ridge_z = 3.0       # centre of the ridge below the rim
groove_gap = 0.05   # groove deeper than the ridge is high
strip_l = 60.0      # free length of the strip, between its held ends
slot_w = 1.2        # room behind the strip to bend into

MAX_STRAIN = 0.01   # PLA, opened again and again
MODULUS = 3000.0    # MPa, PLA

# ============================================================
# SNAP CHECKS
# ============================================================
inner_y = depth / 2 - wall
strip_t = wall + fit + lip_t               # what bends: lid edge up to the slot
bend = hook - fit
leg = (strip_l - lip_w) / 2                # what bends, on each side of the lip
strain = 3 * strip_t * bend / leg ** 2
force = 2 * MODULUS * lid_t * strip_t ** 3 * bend / leg ** 3
assert strain < MAX_STRAIN, f"strip bends too far: strain {strain:.2%}"
assert slot_w > bend + 0.3, "no room for the strip to bend"
assert wall - hook - groove_gap >= 1.2, "groove leaves the wall too thin"
print(f"snap: bends {bend:.2f} mm, strain {strain:.2%}, {force:.0f} N per side")


# ============================================================
# MODEL (assembled position, bed at Z=0)
# ============================================================
def ridge(y, z, r, length):
    """Bar along X with a 45 degree nose of height r that points to +Y."""
    return (cq.Workplane("YZ", origin=(-length / 2, 0, 0))
            .polyline([(y - 0.3, z - r), (y, z - r), (y + r, z), (y, z + r),
                       (y - 0.3, z + r)]).close().extrude(length))


def both_sides(part):
    return part.union(part.mirror("XZ"))


box = (cq.Workplane("XY").box(width, depth, height, centered=(True, True, False))
       .edges("|Z").fillet(corner_r).faces("<Z").edges().chamfer(bed_chamfer))
box = box.cut(
    cq.Workplane("XY", origin=(0, 0, floor_t))
    .box(width - 2 * wall, depth - 2 * wall, height, centered=(True, True, False))
    .edges("|Z").fillet(corner_r - wall))
box = box.cut(both_sides(ridge(inner_y, height - ridge_z, hook + groove_gap, lip_w + 1)))

plate = (cq.Workplane("XY", origin=(0, 0, height))
         .box(width, depth, lid_t, centered=(True, True, False))
         .edges("|Z").fillet(corner_r).faces(">Z").edges().chamfer(bed_chamfer))
lip_y = inner_y - fit                      # outer face of the lip
slot = (cq.Workplane("XY", origin=(0, lip_y - lip_t - slot_w / 2, height - 1))
        .slot2D(strip_l, slot_w).extrude(lid_t + 2))
lip = (cq.Workplane("XY", origin=(0, lip_y - lip_t / 2, height - lip_h))
       .box(lip_w, lip_t, lip_h + 0.5, centered=(True, True, False))
       .faces("<Z").edges().chamfer(0.5))
lid_plain = plate.cut(both_sides(slot)).union(both_sides(lip))
lid = lid_plain.union(both_sides(ridge(lip_y, height - ridge_z, hook, lip_w)))
assert box.val().isValid() and lid.val().isValid()
assert box.solids().size() == 1 and lid.solids().size() == 1

# ============================================================
# FIT CHECKS
# ============================================================
# Closed: the ridges hold the lid down (the box rim holds it from below). On 45
# degree faces the gap at the side turns into the same play up and down.
check_mating(box, lid, clearance=fit + groove_gap, axes=("z",), min_capture=0.5)
# Everything but the ridges has to slide in without bending.
check_motion(box, lid_plain, lambda p, z: p.translate((0, 0, z)), (0, 1, 2, 3, 4, 5))

# ============================================================
# EXPORT
# ============================================================
lid_print = (lid.translate((0, 0, -height - lid_t))
             .rotate((0, 0, 0), (1, 0, 0), 180))
for part, name in ((box, "snap_box"), (lid_print, "snap_lid")):
    cq.exporters.export(part, f"{name}.stl", tolerance=0.01, angularTolerance=0.1)

asm = cq.Assembly(name="Snap lid box")
asm.add(box, name="box")
asm.add(lid, name="lid")
export_assembly(asm, "snap_lid_box.assembly.json", explode={"lid": (0, 0, 25)},
                sections=[("x", 0), ("z", height - ridge_z)])
