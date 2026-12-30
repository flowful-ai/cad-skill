import json
import os
import subprocess
import sys

import cadquery as cq
import numpy as np
import pytest

from conftest import WRAPPER, has_opengl
import mesh_io
import preview


def test_a_wall_looks_flat_and_hides_what_is_behind_it(tmp_path, opengl):
    # Open box with 1.2 mm walls and a post inside, seen from the front
    box = (cq.Workplane("XY").box(100, 40, 60).faces(">Z").shell(-1.2)
           .union(cq.Workplane("XY").box(10, 37, 50)))
    stl = str(tmp_path / "box.stl")
    cq.exporters.export(box, stl)
    image = np.asarray(preview.render_view(mesh_io.load_mesh(stl), 5, -90), dtype=int)
    middle = image[260:340, 220:380]
    red, _, blue = middle.reshape(-1, 3).mean(axis=0)
    assert blue - red > 60  # on the part, not on the background
    assert np.ptp(middle, axis=(0, 1)).max() < 12


def test_no_driver_is_an_error_not_a_crash(good_script):
    # Only Linux has a way to hide the driver.
    if sys.platform != "linux" and has_opengl():
        pytest.skip("this machine has a driver")
    env = {k: v for k, v in os.environ.items() if k != "DISPLAY"}
    env["__EGL_VENDOR_LIBRARY_FILENAMES"] = os.devnull
    result = subprocess.run(
        [sys.executable, WRAPPER, str(good_script), "--preview"],
        capture_output=True, text=True, env=env)
    data = json.loads(result.stdout)
    assert data["success"] is False
    assert "no OpenGL driver" in data["stderr"]
