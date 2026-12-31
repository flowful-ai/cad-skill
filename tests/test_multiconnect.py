import cadquery as cq
import pytest

import mesh_io
from mating import check_mating, check_motion, overlap
from multiconnect import (MulticonnectError, connectors, cut_slots,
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


def test_snap_resists_lifting():
    xs = slot_positions(60)
    plate, pins = cut_slots(_plate(), xs, Z), connectors(xs, Z)
    pinch = [overlap(plate, pins.translate((0, 0, -d))) for d in (0, 1, 10)]
    assert pinch[1] > pinch[0]              # hardest on the way out
    assert pinch[1] < 1.5 * len(xs)         # but a squeeze, not a wall
    assert pinch[2] == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize("plate, xs, z, message", [
    (_plate(y=3), [0], Z, "must lie on Y=0"),
    (_plate(thick=4.5), [0], Z, "breaks through"),
    (_plate(height=35), [0], Z, "reach z="),
    (_plate(), [0], 5, "stick out below"),
    (_plate(), [-10, 10], Z, "25.0 mm apart"),
])
def test_errors_say_what_to_change(plate, xs, z, message):
    with pytest.raises(MulticonnectError, match=message):
        cut_slots(plate, xs, z)


def test_too_narrow():
    with pytest.raises(MulticonnectError, match="no room"):
        slot_positions(20)
