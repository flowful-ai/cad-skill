import json
import os
import subprocess
import sys

import cadquery as cq
import numpy as np
import pytest
import trimesh

from conftest import WRAPPER, has_opengl
import mesh_io
import preview


@pytest.mark.parametrize("size", [100, 1000])
def test_a_wall_looks_flat_and_hides_what_is_behind_it(tmp_path, opengl, size):
    # Open box with 1.2 mm walls and a post inside, seen from the front
    box = (cq.Workplane("XY").box(size, 0.4 * size, 0.6 * size).faces(">Z").shell(-1.2)
           .union(cq.Workplane("XY").box(0.1 * size, 0.4 * size - 2.4, 0.5 * size)))
    stl = str(tmp_path / "box.stl")
    cq.exporters.export(box, stl)
    image = np.asarray(preview.render_view(mesh_io.load_mesh(stl), 5, -90), dtype=int)
    middle = image[260:340, 220:380]
    red, _, blue = middle.reshape(-1, 3).mean(axis=0)
    assert blue - red > 60  # on the part, not on the background
    assert np.ptp(middle, axis=(0, 1)).max() < 12


def test_footer_counts_flipped_triangles():
    tm = trimesh.creation.box((40, 40, 20))
    faces = tm.faces.copy()
    faces[:4] = faces[:4, ::-1]
    flipped = trimesh.Trimesh(tm.vertices, faces, process=False)
    assert "Volume: 32.0 cm" in preview._info_lines(flipped)[0]


def test_no_driver_is_an_error_not_a_crash(good_script):
    # Only Linux has a way to hide the driver.
    env = {k: v for k, v in os.environ.items() if k != "DISPLAY"}
    env["__EGL_VENDOR_LIBRARY_FILENAMES"] = os.devnull
    if has_opengl(env):
        pytest.skip("cannot hide the driver here, or OSMesa renders without one")
    result = subprocess.run(
        [sys.executable, WRAPPER, str(good_script), "--preview"],
        capture_output=True, text=True, env=env)
    data = json.loads(result.stdout)
    assert data["success"] is False
    assert "no OpenGL driver" in data["stderr"]
