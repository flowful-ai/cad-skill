import cadquery as cq
import pytest

import mesh_io
from mating import MatingError, check_mating, check_motion, overlap
from threads import Thread, ThreadError

NECK_H = 10

SIZES = pytest.mark.parametrize("kwargs", [
    dict(major_d=51, pitch=4, starts=2, clearance=0.4),
    dict(major_d=24, pitch=3, starts=1, clearance=0.3),
    dict(major_d=90, pitch=4, starts=3, clearance=0.3),
])


def _pair(thread):
    """A neck and a closed lid, both threaded."""
    r = thread.bore_d / 2
    neck = cq.Workplane("XY").circle(thread.minor_d / 2).circle(
        thread.minor_d / 2 - 2).extrude(NECK_H)
    lid = cq.Workplane("XY").circle(r + 2.5).extrude(NECK_H + 2).cut(
        cq.Workplane("XY").circle(r).extrude(NECK_H))
    return thread.external(neck, 0, NECK_H), thread.internal(lid, 0, NECK_H)


@SIZES
def test_pair_prints(tmp_path, kwargs):
    thread = Thread(**kwargs)
    for name, part in zip(("neck", "lid"), _pair(thread)):
        path = tmp_path / f"{name}.stl"
        cq.exporters.export(part, str(path), tolerance=0.01, angularTolerance=0.1)
        mesh = mesh_io.load_mesh(str(path))
        assert mesh.is_watertight, name
        assert mesh.body_count == 1, name
        if name == "neck":
            assert mesh.extents[0] == pytest.approx(thread.major_d, abs=0.1)


@SIZES
def test_pair_fits_and_turns(kwargs):
    thread = Thread(**kwargs)
    neck, lid = _pair(thread)
    check_mating(neck, lid, clearance=thread.clearance, axes=("x",))
    check_motion(neck, lid, thread.unscrew, (0.2,))
    # Play up and down is as announced, and a straight pull is held.
    assert overlap(neck, lid.translate((0, 0, thread.play - 0.05))) < 0.01
    assert overlap(neck, lid.translate((0, 0, thread.play + 0.2))) > 1


def test_lifting_without_turning_collides():
    thread = Thread(major_d=30, pitch=4)
    neck, lid = _pair(thread)
    with pytest.raises(MatingError):
        check_motion(neck, lid, lambda p, z: p.translate((0, 0, z)), (2,))


@pytest.mark.parametrize("kwargs, message", [
    (dict(major_d=8, pitch=1.25), "too fine"),
    (dict(major_d=50, pitch=2, clearance=0.4), "barely overlap"),
    (dict(major_d=12, pitch=4), "too small"),
])
def test_unprintable_threads_rejected(kwargs, message):
    with pytest.raises(ThreadError, match=message):
        Thread(**kwargs)


def test_too_short_and_wrong_cylinder_rejected():
    thread = Thread(major_d=50, pitch=4)
    core = cq.Workplane("XY").circle(thread.minor_d / 2).extrude(NECK_H)
    with pytest.raises(ThreadError, match="turns of thread"):
        thread.external(core, 0, 4)
    with pytest.raises(ThreadError, match="did not join"):
        thread.external(cq.Workplane("XY").circle(15).extrude(NECK_H), 0, NECK_H)
