"""Jar with a two-start screw lid that opens in just under a turn.

Print: jar upright, lid upside down (its top on the bed), as exported.
No supports. PETG, 0.2 mm layers, 3 walls.
"""
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from assembly import export_assembly
from mating import check_mating, check_motion
from threads import Thread

# ============================================================
# PARAMETERS (mm)
# ============================================================
outer_d = 60.0
total_h = 45.0        # closed
wall = 2.4            # body, and neck behind the thread
floor_t = 2.0
lid_top = 2.4
lid_wall = 2.4        # behind the thread
bed_chamfer = 0.8
turns = 1.0           # to open (the tapered ends of the thread save about 0.1)
seat_gap = 0.4        # skirt to shoulder, so that the lid closes on the rim
grips, grip_r, grip_depth = 20, 3.0, 1.0

thread = Thread(major_d=outer_d - 2 * (grip_depth + lid_wall + 0.4),
                pitch=4.0, starts=2, clearance=0.4)

# ============================================================
# DERIVED
# ============================================================
R = outer_d / 2
# The thread needs the turns plus the height of a ridge.
neck_h = turns * thread.lead + 1.5 * thread.pitch
rim_z = total_h - lid_top
shoulder_z = rim_z - neck_h
mouth_r = thread.minor_d / 2 - wall
cone_h = 1.1 * (R - wall - mouth_r)        # ceiling under the shoulder, over 45 deg
cone_top = shoulder_z - 1

# ============================================================
# MODEL (closed position, bed at Z=0)
# ============================================================
def revolve(points):
    return cq.Workplane("XZ").polyline(points).close().revolve(
        360, (0, 0, 0), (0, 1, 0))


neck_r = thread.minor_d / 2
jar = revolve([(0, 0), (R - bed_chamfer, 0), (R, bed_chamfer), (R, shoulder_z),
               (neck_r, shoulder_z), (neck_r, rim_z), (0, rim_z)])
cavity = [(0, floor_t), (R - wall, floor_t), (R - wall, cone_top - cone_h),
          (mouth_r, cone_top), (mouth_r, rim_z + 1), (0, rim_z + 1)]
jar = thread.external(jar.cut(revolve(cavity)), shoulder_z, rim_z)

lid_z = shoulder_z + seat_gap
lid = (cq.Workplane("XY", origin=(0, 0, lid_z)).circle(R).extrude(total_h - lid_z)
       .cut(cq.Workplane("XY", origin=(0, 0, lid_z))
            .polarArray(R - grip_depth + grip_r, 0, 360, grips)
            .circle(grip_r).extrude(total_h))
       .edges("|Z").fillet(bed_chamfer + 0.4)
       .faces(">Z").edges().chamfer(bed_chamfer))
lid = lid.cut(cq.Workplane("XY", origin=(0, 0, lid_z))
              .circle(thread.bore_d / 2).extrude(rim_z - lid_z))
lid = thread.internal(lid, lid_z, rim_z)

# ============================================================
# FIT CHECKS (a few seconds each on a thread)
# ============================================================
check_mating(jar, lid, clearance=thread.clearance, axes=("x",))
check_motion(jar, lid, thread.unscrew, (0.25, 0.6))

# ============================================================
# EXPORT
# ============================================================
lid_print = lid.translate((0, 0, -total_h)).rotate((0, 0, 0), (1, 0, 0), 180)
for part, name in ((jar, "screw_jar"), (lid_print, "screw_jar_lid")):
    cq.exporters.export(part, f"{name}.stl", tolerance=0.01, angularTolerance=0.1)

asm = cq.Assembly(name="Screw jar")
asm.add(jar, name="jar")
asm.add(lid, name="lid")
export_assembly(asm, "screw_jar.assembly.json", explode={"lid": (0, 0, 30)},
                sections=[("x", 0), ("z", (shoulder_z + rim_z) / 2)])
