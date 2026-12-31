"""Multiboard mount for a handheld turbo fan (EX-01): an open cup for its base.

The fan stands upright in the cup and lifts straight out. The front is low in
the middle, so the hand reaches the handle. Both ends are open down to the hole
in the fan's base, for a strap, so the nozzle can point left or right. The
floor is open below the slots in the base.

It hangs on two Multiconnect connectors in neighbouring large holes of the
board: slide it down over them until it clicks.

Print: upright as modelled (floor on the bed), no supports.
    python3 run_cadquery_model.py examples/multiboard_fan_mount.py --preview --strict --bed a1
"""

import sys
from pathlib import Path

import cadquery as cq

# In your own project, copy assembly.py, mating.py and multiconnect.py next to
# your script instead of this path shim (it only resolves them inside this repo).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from assembly import export_assembly
from mating import check_mating, check_motion, overlap
from multiconnect import ABOVE, BACK_T, connectors, cut_slots, slot_positions

# ============================================================
# PARAMETERS
# ============================================================
# Fan, measured with calipers
base_w = 60.2          # mm - base cap, along the board
base_d = 38.1          # mm - base cap over its round pads, away from the board
handle_w = 51.0        # mm
handle_d = 28.0        # mm
# Fan, estimated from photos
base_h = 14.0          # mm - height of the base cap
base_r = 9.0           # mm - its corners
pad_t = 0.7            # mm - how far the round pads stand out
handle_h = 120.0       # mm
head_d = 41.0          # mm - thickness, away from the board
head_l = 62.0          # mm - without the nozzle
nozzle_l = 45.0        # mm

# Cup
fit_clearance = 0.8    # mm - per side, loose enough to drop the fan in
wall = 2.8             # mm
floor_t = 3.0          # mm
post_h = 22.0          # mm - front corners, above the floor
front_h = 11.0         # mm - middle of the front, above the floor
post_w = 11.0          # mm - width of a front corner at the top
pocket_r = 5.0         # mm - inside corners (less than those of the fan)
lead_in = 1.0          # mm - chamfer inside the rim
vent_w = 44.0          # mm - floor opening; the slots in the base span 37 x 22
vent_d = 25.0          # mm
notch_w = 11.0         # mm - opening at both ends
notch_z = 3.0          # mm - its bottom, above the floor

# Back plate
back_h = 42.0          # mm
top_margin = 3.0       # mm - plate left above the slots

# ============================================================
# DERIVED + CHECKS
# ============================================================
pocket_w = base_w + 2 * fit_clearance
pocket_d = base_d + 2 * fit_clearance
outer_w = pocket_w + 2 * wall
outer_d = BACK_T + pocket_d + wall
rim_z = floor_t + post_h
slope = back_h - rim_z
connector_z = back_h - top_margin - ABOVE
slot_xs = slot_positions(outer_w)
fan_y = -(BACK_T + pocket_d / 2)                   # fan axis

assert pocket_r <= base_r, "the corners of the fan would jam"
assert front_h >= 0.7 * base_h, "front too low to hold the base"
assert front_h < base_h, "front hides the edge of the base, no reason to cut it"
assert min(base_w - vent_w, base_d - vent_d) / 2 >= 5, "too little floor left"
assert -fan_y > head_d / 2 + 2, "fan head would touch the board"

# ============================================================
# MODEL  (board is the plane Y=0, the cup points to Y-, Z=0 on the bed)
# ============================================================
body = (
    cq.Workplane("XY", origin=(0, -outer_d / 2, 0))
    .box(outer_w, outer_d, back_h, centered=(True, True, False))
    .edges("|Z and <Y").fillet(pocket_r + wall)
    .faces("<Z").edges().chamfer(0.8)
)

# Sides slope at 45 degrees from the top of the back down to the rim
body = body.cut(
    cq.Workplane("YZ", origin=(-outer_w, 0, 0))
    .polyline([(-BACK_T, back_h + 1), (-BACK_T, back_h),
               (-BACK_T - slope, rim_z), (-outer_d - 1, rim_z),
               (-outer_d - 1, back_h + 1)]).close()
    .extrude(2 * outer_w)
)
body = body.faces(">Z").edges("|Y").chamfer(4.0)

pocket = (
    cq.Workplane("XY", origin=(0, fan_y, floor_t))
    .box(pocket_w, pocket_d, back_h, centered=(True, True, False))
    .edges("|Z").fillet(pocket_r)
)
# Widens the rim, but not below the side slopes, where it would leave a ledge
rim = (
    cq.Workplane("XY", origin=(0, fan_y, rim_z))
    .sketch().rect(pocket_w + 2 * lead_in, pocket_d + 2 * lead_in)
    .vertices().fillet(pocket_r + lead_in).finalize()
    .extrude(-2 * lead_in, taper=45)
    .intersect(cq.Workplane("XY", origin=(0, -BACK_T - slope - outer_d / 2, 0))
               .box(2 * outer_w, outer_d, 2 * back_h))
)
vent = (
    cq.Workplane("XY", origin=(0, fan_y, -1))
    .box(vent_w, vent_d, floor_t + 2, centered=(True, True, False))
    .edges("|Z").fillet(5.0)
)
body = body.cut(pocket).cut(rim).cut(vent)

# Low front: a trapezoid with 45 degree sides and rounded corners
front_z = floor_t + front_h
half_top = outer_w / 2 - post_w
half_low = half_top - (rim_z - front_z)
body = body.cut(
    cq.Workplane("XZ", origin=(0, fan_y - pocket_d / 2 + pocket_r, 0))
    .polyline([(-half_low, front_z), (half_low, front_z),
               (half_top + 20, rim_z + 20), (-half_top - 20, rim_z + 20)]).close()
    .extrude(outer_d)
    .edges("|Y and <Z").fillet(6.0)
)
# Open ends
body = body.cut(
    cq.Workplane("XY", origin=(0, fan_y, floor_t + notch_z))
    .box(2 * outer_w, notch_w, back_h, centered=(True, True, False))
    .edges("|X and <Z").fillet(4.0)
)

result = cut_slots(body, slot_xs, connector_z)
assert result.val().isValid() and result.solids().size() == 1

# ============================================================
# STAND-INS  (not exported)
# ============================================================
pins = connectors(slot_xs, connector_z)

base = (
    cq.Workplane("XY", origin=(0, fan_y, floor_t))
    .box(base_w, base_d - 2 * pad_t, base_h, centered=(True, True, False))
    .edges("|Z").fillet(base_r)
    .union(cq.Workplane("XZ", origin=(0, fan_y + base_d / 2, floor_t + base_h / 2))
           .pushPoints([(-18, 0), (18, 0)]).circle(4).extrude(base_d))
)
strap_hole = (cq.Workplane("XY", origin=(base_w / 2, fan_y, floor_t + 5))
              .box(6, 3.5, 2.5))
vents = (
    cq.Workplane("XY", origin=(0, fan_y, floor_t))
    .pushPoints([(x, y) for x in (-15, -10, -5, 5, 10, 15) for y in (-6, 6)])
    .slot2D(8, 1.5, 90).extrude(1.5)
)
head_z = floor_t + base_h + handle_h + head_d / 2 - 4
fan = (
    base.cut(strap_hole).cut(vents)
    .union(cq.Workplane("XY", origin=(0, fan_y, floor_t + base_h))
           .box(handle_w, handle_d, handle_h, centered=(True, True, False))
           .edges("|Z").fillet(8))
    .union(cq.Workplane("YZ", origin=(-head_l / 2, fan_y, head_z))
           .polygon(8, head_d, circumscribed=True).extrude(head_l))
    .union(cq.Workplane("YZ", origin=(-head_l / 2, fan_y, head_z))
           .circle(head_d / 2 - 1).workplane(offset=-nozzle_l).circle(9).loft())
    .cut(cq.Workplane("YZ", origin=(-head_l / 2 - nozzle_l, fan_y, head_z))
         .circle(6.5).extrude(12))
    .cut(cq.Workplane("YZ", origin=(head_l / 2 - 8, fan_y, head_z))
         .circle(head_d / 2 - 4).extrude(8))
)
turned = fan.rotate((0, fan_y, 0), (0, fan_y, 1), 180)

# ============================================================
# CHECKS IN USE
# ============================================================
# Drop the fan in and take it out, nozzle to either side
for way in (fan, turned):
    check_motion(result, way, lambda p, z: p.translate((0, 0, z)), range(0, 31, 5))
# Knocked from the side or the front, it stays in
check_mating(result, fan, clearance=fit_clearance, axes=("x", "y"))
# The mount slides down over the connectors, and cannot come off the board
no_snap = cut_slots(body, slot_xs, connector_z, snap=False)
check_motion(no_snap, pins, lambda p, z: p.translate((0, 0, -z)), range(0, 41, 5))
check_mating(no_snap, pins, clearance=0.25, axes=("x", "y"))
# Pulled up with the fan, it has to squeeze past the snap
assert overlap(result, pins.translate((0, 0, -1))) > overlap(result, pins) > 0

# ============================================================
# EXPORT
# ============================================================
asm = cq.Assembly(name="Multiboard fan mount")
asm.add(result, name="mount")
asm.add(pins, name="connectors")
asm.add(fan, name="fan (approximate)")
export_assembly(asm, "multiboard_fan_mount.assembly.json",
                explode={"connectors": (0, 40, 0),
                         "fan (approximate)": (0, 0, 60)},
                sections=[("x", slot_xs[1]), ("y", fan_y), ("z", floor_t + 5)])

cq.exporters.export(result, "multiboard_fan_mount.stl",
                    tolerance=0.01, angularTolerance=0.1)
bb = result.val().BoundingBox()
print(f"{bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f} mm, "
      f"{result.val().Volume() / 1000:.0f} cm3")
