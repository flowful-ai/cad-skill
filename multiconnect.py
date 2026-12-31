"""Multiconnect slots, to hang a part on a Multiboard wall.

The connectors screw into the large holes of the board, 25 mm apart. The part
slides down over them and clicks. Model it as it hangs, with its flat back on
the plane Y=0 and everything else at Y-:

    from multiconnect import cut_slots, slot_positions, connectors
    xs = slot_positions(width)
    part = cut_slots(part, xs, z=25)          # z: height of the connectors
    check_mating(part, connectors(xs, 25), ...)

The slots print upright without supports: they end in a 45 degree point, not
in the usual round top. The snap is the one of Multiconnect v2, whose slots
also take v1 connectors.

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
_SNAP, _SNAP_H = 0.4, 8.0   # mm the snap stands out, and the ramp below it

SLOT_R = _SLOT[0][0]
SLOT_DEPTH = _SLOT[-1][1]
ABOVE = SLOT_R * 2 ** 0.5   # mm from the connector centre to the slot's point
MIN_WALL = 1.2


class MulticonnectError(ValueError):
    pass


def slot_positions(width, margin=2.0):
    """X of every slot that fits a back of this width, centred on X=0."""
    n = int((width - 2 * (SLOT_R + margin)) // PITCH) + 1
    if width < 2 * (SLOT_R + margin):
        raise MulticonnectError(
            f"a back {width:.1f} mm wide has no room for a slot; "
            f"needs {2 * (SLOT_R + margin):.1f} mm")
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
                    (side * SLOT_R, 0), (side * (SLOT_R - _SNAP), 0),
                    (side * SLOT_R, -_SNAP_H)]).close().extrude(SLOT_DEPTH))
    # The lower half of the revolved end would remove the snap again
    top = _revolved(_SLOT).intersect(
        cq.Workplane("XY").box(50, 50, 50, centered=(True, True, False)))
    return run.union(top).union(point)


def cut_slots(part, xs, z, snap=True):
    """`part` with a slot at each X in `xs`, open at the bottom, that holds
    connectors at height `z`."""
    bb = part.val().BoundingBox()
    if abs(bb.ymax) > 0.01:
        raise MulticonnectError(
            f"the back must lie on Y=0 and the part at Y-, but it ends at Y={bb.ymax:.2f}")
    if z - bb.zmin < _CONNECTOR[0][0]:
        raise MulticonnectError(
            f"connectors at z={z:.1f} stick out below the part; "
            f"needs z={bb.zmin + _CONNECTOR[0][0]:.1f} or more")
    if any(b - a < PITCH - 0.01 for a, b in zip(sorted(xs), sorted(xs)[1:])):
        raise MulticonnectError(f"slots must be {PITCH} mm apart or a multiple of it")
    top = z + ABOVE + MIN_WALL
    if bb.zmax < top:
        raise MulticonnectError(
            f"the slots need the back to reach z={top:.1f}, it ends at {bb.zmax:.1f}")
    length = z - bb.zmin + 1
    for x in xs:
        # The slot moved 1.2 mm deeper has to be solid there, bed chamfer aside
        behind = slot(length, snap=False).translate((x, -MIN_WALL, z)).intersect(
            cq.Workplane("XY", origin=(x, -SLOT_DEPTH - MIN_WALL / 2, bb.zmin + 1))
            .box(50, MIN_WALL, 2 * length + 50, centered=(True, True, False)))
        if _volume(behind.cut(part)) > 0.5:
            raise MulticonnectError(
                f"the slot at x={x:.1f} breaks through: it needs a solid back "
                f"{SLOT_DEPTH + MIN_WALL:.2f} mm thick or more (usually {BACK_T}) "
                f"up to z={top:.1f}")
        part = part.cut(slot(length, snap).translate((x, 0, z)))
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
