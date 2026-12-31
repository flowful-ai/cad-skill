import cadquery as cq
import pytest

import mesh_io
from mating import check_mating, check_motion
from multiconnect import (ABOVE, MulticonnectError, connectors, cut_slots,
                          slot_positions)

Z = 25


def _plate(width=60, thick=6.5, height=45, y=0):
    return cq.Workplane("XY", origin=(0, y - thick / 2, 0)).box(
        width, thick, height, centered=(True, True, False))


@pytest.mark.parametrize("width, xs", [
    (25, [0]), (49, [0]), (50, [-12.5, 12.5]), (75, [-25, 0, 25])])
def test_slot_positions(width, xs):
    assert slot_positions(width) == xs


@pytest.mark.parametrize("snap", [True, False])
def test_prints_without_supports(tmp_path, snap):
    path = tmp_path / "plate.stl"
    cq.exporters.export(cut_slots(_plate(), slot_positions(60), Z, snap), str(path),
                        tolerance=0.01, angularTolerance=0.1)
    mesh = mesh_io.load_mesh(str(path))
    assert mesh.is_watertight and mesh.body_count == 1
    assert mesh_io.find_overhangs(mesh)["area_mm2"] == 0


def test_slides_on_and_holds():
    xs = slot_positions(60)
    plate, pins = cut_slots(_plate(), xs, Z, snap=False), connectors(xs, Z)
    check_mating(plate, pins, clearance=0.25, axes=("x", "y"))
    check_motion(plate, pins, lambda p, z: p.translate((0, 0, -z)), range(0, 41, 4))


def test_snap_clicks():
    """Free when seated, then a squeeze to get past: a peak, not friction."""
    plate = cut_slots(_plate(30), [0], Z)

    def squeeze(lift):
        """How far the connector sinks into the slot walls, in mm."""
        hit = plate.intersect(connectors([0], Z - lift))
        solids = hit.solids().vals()
        return max((s.BoundingBox().xlen for s in solids), default=0)

    assert squeeze(0) == 0
    assert squeeze(1.5) < squeeze(3)
    assert squeeze(3) == pytest.approx(0.25, abs=0.03)
    assert squeeze(6) < squeeze(3)
    assert squeeze(12) == 0


def test_front_may_hang_lower_than_the_back():
    front = cq.Workplane("XY", origin=(0, -16.5, -20)).box(
        60, 20, 40, centered=(True, True, False))
    part = cut_slots(_plate().union(front), slot_positions(60), Z)
    assert part.val().BoundingBox().zmin == pytest.approx(-20)


def test_smallest_back():
    assert cut_slots(_plate(28, 5.35, 28), [0], 28 - 1.2 - ABOVE).val().isValid()


@pytest.mark.parametrize("plate, xs, z, message", [
    (_plate(y=3), [0], Z, "must lie on Y=0"),
    (_plate(thick=4.5), [0], Z, "breaks out"),
    (_plate().cut(_plate(60, 3, 10).translate((0, 0, 5))), [0], Z, "breaks out"),
    (_plate(height=35), [0], Z, "reach z="),
    (_plate(), [0], 5, "stick out below"),
    (_plate(), [-10, 10], Z, "do not meet the holes"),
    (_plate(100), [0, 37.5], Z, "do not meet the holes"),
    (_plate(20.4), [0], Z, "make it wider"),
    (_plate().translate((40, 0, 0)), [-12.5, 12.5], Z, "centre it"),
    (_plate(), [], Z, "no slots"),
])
def test_errors_say_what_to_change(plate, xs, z, message):
    with pytest.raises(MulticonnectError, match=message):
        cut_slots(plate, xs, z)


def test_too_narrow():
    with pytest.raises(MulticonnectError, match="no room"):
        slot_positions(20)
