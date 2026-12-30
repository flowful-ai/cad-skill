import os
import subprocess
import sys

import cadquery as cq
import pytest

import mesh_io


def test_load_mesh_valid(tmp_stl):
    tm = mesh_io.load_mesh(str(tmp_stl))
    assert len(tm.vertices) > 0
    assert len(tm.faces) > 0
    assert tm.is_watertight


def test_load_mesh_missing_file(tmp_path):
    with pytest.raises(ValueError, match="Failed to load STL"):
        mesh_io.load_mesh(str(tmp_path / "nope.stl"))


def test_load_mesh_empty_file(tmp_path):
    empty = tmp_path / "empty.stl"
    empty.write_bytes(b"")
    with pytest.raises(ValueError):
        mesh_io.load_mesh(str(empty))


def test_load_mesh_no_vtk_import():
    """mesh_io must not pull in VTK (it's the whole point of the split)."""
    code = "import sys, mesh_io; sys.exit('vtkmodules' in sys.modules)"
    root = os.path.dirname(mesh_io.__file__)
    assert subprocess.run([sys.executable, "-c", code], cwd=root).returncode == 0


def test_parse_bed_forms():
    assert mesh_io.parse_bed("A1") == (256, 256, 256)
    assert mesh_io.parse_bed("a1-mini") == (180, 180, 180)
    assert mesh_io.parse_bed("250x210x220") == (250.0, 210.0, 220.0)
    assert mesh_io.parse_bed("200") == (200.0, 200.0, 200.0)
    assert mesh_io.parse_bed("Ender-3 V2") == (220, 220, 250)
    assert mesh_io.parse_bed("X1 Carbon") == (256, 256, 256)
    assert mesh_io.parse_bed("MINI+") == (180, 180, 180)
    assert mesh_io.parse_bed("Ender-3 S1") == (220, 220, 270)
    for bad in ("", "10x10", "250x-210x220", "inf", "nan", "0"):
        with pytest.raises(ValueError, match="printer name"):
            mesh_io.parse_bed(bad)


def test_bed_fit_allows_rotation_and_reports_overflow():
    bed = (250, 210, 220)
    # Usable area is 240 x 200 with the 5 mm margin.
    assert mesh_io.bed_fit((230, 190, 10), bed)[0]
    # 190 x 230 needs the 90 degree turn.
    assert mesh_io.bed_fit((190, 230, 10), bed)[0]
    fits, msg = mesh_io.bed_fit((245, 100, 10), bed)
    assert not fits and "245.0x100.0" in msg
    fits, msg = mesh_io.bed_fit((100, 100, 300), bed)
    assert not fits and "height 300.0" in msg


def test_estimate_mass_hollow_less_than_solid(tmp_stl):
    tm = mesh_io.load_mesh(str(tmp_stl))
    solid = abs(tm.volume) / 1000 * 1.24
    est = mesh_io.estimate_mass(tm)
    # A 10 mm cube is mostly skin: estimate sits between 15% and 100% solid.
    assert solid * 0.15 < est < solid
    assert mesh_io.estimate_mass(tm, infill=1.0) == pytest.approx(solid)


def overhangs(tmp_path, model):
    path = str(tmp_path / "model.stl")
    cq.exporters.export(model, path, tolerance=0.01, angularTolerance=0.1)
    return mesh_io.find_overhangs(mesh_io.load_mesh(path))


def test_overhangs_ignore_the_bed_face(tmp_path):
    # Centred on the origin: the bed is the lowest Z, not Z=0.
    assert overhangs(tmp_path, cq.Workplane("XY").box(40, 40, 10))["area_mm2"] == 0


def test_overhangs_measure_and_locate_a_ceiling(tmp_path):
    stem = cq.Workplane("XY").box(10, 10, 20, centered=(True, True, False))
    top = cq.Workplane("XY").workplane(offset=20).box(
        60, 60, 5, centered=(True, True, False))
    found = overhangs(tmp_path, stem.union(top))
    assert found["area_mm2"] == pytest.approx(60 * 60 - 10 * 10)
    assert found["regions"] == [{
        "area_mm2": found["area_mm2"],
        "min": [-30, -30, 20], "max": [30, 30, 20],
    }]


@pytest.mark.parametrize("lean, flagged", [(10, False), (45, False), (50, True)])
def test_overhangs_limit_is_45_degrees_from_vertical(tmp_path, lean, flagged):
    flare = cq.Workplane("XY").circle(20).extrude(10, taper=-lean)
    assert (overhangs(tmp_path, flare)["area_mm2"] > 0) is flagged


def test_overhangs_count_separate_regions(tmp_path):
    block = cq.Workplane("XY").box(60, 20, 20)
    tunnels = cq.Workplane("XZ").pushPoints([(-15, 0), (15, 0)]).rect(8, 8)
    found = overhangs(tmp_path, block.cut(tunnels.extrude(30, both=True)))
    assert [r["area_mm2"] for r in found["regions"]] == [160, 160]
