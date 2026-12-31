"""Multiconnect slots, to hang a part on a Multiboard wall.

The connectors screw into the large holes of the board, 25 mm apart. The part
slides down over them and clicks. Model it as it hangs, with its flat back on
the plane Y=0 and everything else at Y-:

    from multiconnect import cut_slots, slot_positions, connectors
    xs = slot_positions(width)
    part = cut_slots(part, xs, z=25)          # z: height of the connectors
    check_mating(part, connectors(xs, 25), ...)

The slots print upright without supports: they end in a 45 degree point, not
in the usual round top. The snap is as high as the one of Multiconnect v2, but
sits lower, so that the widest part of the connector pops past it. That works
with any connector that is round there, not only with those made for v2.

Dimensions: Multiconnect by David D, as used in QuackWorks
(https://github.com/AndyLevesque/QuackWorks).

Vendored like gridfinity.py: copy it next to the model script.
"""
import cadquery as cq

PITCH = 25.0        # mm between neighbouring holes of the board
BACK_T = 6.5        # mm, usual thickness of a back plate with slots
# Outlines as (radius, distance from the deep end)
_SLOT = [(10.15, 0), (10.15, 1.2121), (7.65, 3.712), (7.65, 4.15)]
_CONNECTOR = [(10, 0), (10, 1), (7.5, 3.5), (7.5, 4)]
_SNAP = 0.4         # mm the snap stands out: squeezes the connector 0.25 per side
_SNAP_Z = 3.0       # mm from the connector centre down to its crest
_SNAP_RAMP = 7.0    # mm, below the crest

SLOT_R = _SLOT[0][0]
SLOT_DEPTH = _SLOT[-1][1]
ABOVE = SLOT_R * 2 ** 0.5   # mm from the connector centre to the slot's point
MIN_WALL = 1.2


class MulticonnectError(ValueError):
    pass


def slot_positions(width, margin=2.0):
    """X of every slot that fits a back of this width, centred on X=0."""
    room = width - 2 * (SLOT_R + margin)
    if room < 0:
        raise MulticonnectError(
            f"a back {width:.1f} mm wide has no room for a slot; "
            f"needs {2 * (SLOT_R + margin):.1f} mm")
    n = int(room // PITCH) + 1
    return [(i - (n - 1) / 2) * PITCH for i in range(n)]


def slot(length, snap=True):
    """Cutter for one slot: connector centre at the origin, open at Y=0,
    running `length` down."""
    # Two half strips, one along each upper side of a square standing on its
    # corner, overlap in the point.
    half = _strip([(0, 0), (0, -SLOT_DEPTH)], _edge(_SLOT), SLOT_R)
    other = half.mirror("YZ").rotate((0, 0, 0), (0, 1, 0), 90)
    point = half.intersect(other).rotate((0, 0, 0), (0, 1, 0), -45)
    right = _edge(_SLOT)
    run = _strip([(-x, y) for x, y in reversed(right)], right, length).mirror("XY")
    if snap:
        for side in (1, -1):
            run = run.cut(
                cq.Workplane("XZ").polyline([
                    (side * SLOT_R, _SNAP - _SNAP_Z),
                    (side * (SLOT_R - _SNAP), -_SNAP_Z),
                    (side * SLOT_R, -_SNAP_Z - _SNAP_RAMP)]).close().extrude(SLOT_DEPTH))
    # Upper half only: the lower one would remove the snap again
    top = _revolved(_SLOT).intersect(
        cq.Workplane("XY").box(50, 50, 50, centered=(True, True, False)))
    return run.union(top).union(point)


def cut_slots(part, xs, z, snap=True):
    """`part` with a slot at each X in `xs`, open at the bottom, that holds
    connectors at height `z`."""
    if not xs:
        raise MulticonnectError("no slots given: the part could not be hung")
    xs = sorted(xs)
    for a, b in zip(xs, xs[1:]):
        steps = (b - a) / PITCH
        if steps < 0.99 or abs(steps - round(steps)) > 0.01:
            raise MulticonnectError(
                f"slots {b - a:.1f} mm apart do not meet the holes of the board; "
                f"use {PITCH:.0f} mm or a multiple of it")
    ymax = part.val().BoundingBox().ymax
    if abs(ymax) > 0.01:
        raise MulticonnectError(
            f"the back must lie on Y=0 and the part at Y-, but it ends at Y={ymax:.2f}")

    # Only the back counts: the front may hang lower or stand higher
    depth, beside = SLOT_DEPTH + MIN_WALL, SLOT_R + MIN_WALL
    back = part.intersect(cq.Workplane("XY", origin=(0, -depth / 2, 0)).box(
        1e4, depth, 1e4)).val().BoundingBox()
    if xs[0] - beside < back.xmin - 0.01 or xs[-1] + beside > back.xmax + 0.01:
        raise MulticonnectError(
            f"slots at x={xs} need the back to span x={xs[0] - beside:.1f} to "
            f"{xs[-1] + beside:.1f}, it spans {back.xmin:.1f} to {back.xmax:.1f}; "
            "make it wider, or centre it on X=0 when using slot_positions()")
    if z - back.zmin < _CONNECTOR[0][0]:
        raise MulticonnectError(
            f"connectors at z={z:.1f} stick out below the back; "
            f"needs z={back.zmin + _CONNECTOR[0][0]:.1f} or more")
    top = z + ABOVE + MIN_WALL
    if back.zmax < top - 0.01:
        raise MulticonnectError(
            f"the slots need the back to reach z={top:.1f}, it ends at {back.zmax:.1f}")

    length = z - back.zmin + 1
    cutter, plain = slot(length, snap), slot(length, snap=False)
    # What has to be solid around a slot, 1 mm above the bed for its chamfer:
    # walls and lips up to the connector, and the wall behind all of it
    around = cq.Workplane("XY", origin=(0, -depth / 2, 2 - length)).box(
        2 * beside, depth, length - 2, centered=(True, True, False)).cut(plain)
    around = around.union(plain.translate((0, -MIN_WALL, 0)).intersect(
        cq.Workplane("XY", origin=(0, 0, 2 - length)).box(
            50, 2 * depth, 2 * length + 50, centered=(True, True, False))).cut(plain))
    for x in xs:
        if _volume(around.translate((x, 0, z)).cut(part)) > 0.5:
            raise MulticonnectError(
                f"the slot at x={x:.1f} breaks out of the back: it needs solid "
                f"material {depth:.2f} mm deep (usually {BACK_T}) and "
                f"{MIN_WALL} mm beside it, up to z={top:.1f}")
        part = part.cut(cutter.translate((x, 0, z)))
    if not part.val().isValid() or part.solids().size() != 1:
        raise MulticonnectError("the slots cut the part to pieces; make it wider or thicker")
    return part


def connectors(xs, z):
    """Stand-ins for the connectors on the board, for fit checks and the viewer."""
    result = cq.Workplane("XY")
    for x in xs:
        result = result.union(_revolved(_CONNECTOR).translate((x, 0, z)))
    return result


def _volume(shape):
    return shape.val().Volume() if shape.vals() else 0.0


def _edge(profile):
    return [(r, y - profile[-1][1]) for r, y in profile]


def _strip(left, right, length):
    return cq.Workplane("XY").polyline(right + left).close().extrude(length)


def _revolved(profile):
    depth = profile[-1][1]
    return cq.Workplane("XY").polyline(
        [(0, -depth)] + _edge(profile) + [(0, 0)]).close().revolve(
        360, (0, 0, 0), (0, 1, 0))
