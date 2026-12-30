import json
import os
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRAPPER = os.path.join(REPO_ROOT, "run_cadquery_model.py")
sys.path.insert(0, REPO_ROOT)


def run(script_path, *extra_args):
    """Run a script through the wrapper. Returns (exit code, parsed JSON)."""
    result = subprocess.run(
        [sys.executable, WRAPPER, str(script_path), *extra_args],
        capture_output=True, text=True,
    )
    data = json.loads(result.stdout) if result.stdout.strip() else None
    return result.returncode, data


def skip_without_opengl(message):
    if os.name == "nt" and "OpenGL 2.0 is required" in message:
        pytest.skip("no GPU driver, as on GitHub's Windows runners")


@pytest.fixture(scope="session")
def opengl():
    """For tests that render in this process. Tries once: after a first
    failure, pyglet fails with other errors that say nothing of the cause."""
    import preview  # first: it picks the OpenGL platform
    try:
        preview.pyrender.OffscreenRenderer(8, 8).delete()
    except Exception as e:
        skip_without_opengl(str(e))
        raise


@pytest.fixture
def tmp_stl(tmp_path):
    """Generate a watertight 10mm cube STL on demand."""
    stl = tmp_path / "cube.stl"
    script = tmp_path / "cube.py"
    script.write_text(
        "import cadquery as cq\n"
        "r = cq.Workplane('XY').box(10, 10, 10)\n"
        f"cq.exporters.export(r, {str(stl)!r},"
        " tolerance=0.01, angularTolerance=0.1)\n"
    )
    subprocess.run([sys.executable, str(script)], check=True, cwd=str(tmp_path))
    return stl


@pytest.fixture
def good_script(tmp_path):
    """CadQuery script that writes a watertight cube next to itself."""
    script = tmp_path / "good_model.py"
    script.write_text(
        "import cadquery as cq\n"
        "r = cq.Workplane('XY').box(10, 10, 10)\n"
        "cq.exporters.export(r, 'good_model.stl',"
        " tolerance=0.01, angularTolerance=0.1)\n"
    )
    return script


@pytest.fixture
def step_script(tmp_path):
    """CadQuery script that writes both an STL and a STEP next to itself."""
    script = tmp_path / "step_model.py"
    script.write_text(
        "import cadquery as cq\n"
        "r = cq.Workplane('XY').box(10, 10, 10)\n"
        "cq.exporters.export(r, 'step_model.stl',"
        " tolerance=0.01, angularTolerance=0.1)\n"
        "cq.exporters.export(r, 'step_model.step')\n"
    )
    return script


@pytest.fixture
def bad_script(tmp_path):
    """CadQuery script that raises (fillet radius too large)."""
    script = tmp_path / "bad.py"
    script.write_text(
        "import cadquery as cq\n"
        "cq.Workplane('XY').box(10, 10, 10).edges('|Z').fillet(99)\n"
    )
    return script


@pytest.fixture
def empty_script(tmp_path):
    """Script that exits 0 without writing any STL."""
    script = tmp_path / "empty.py"
    script.write_text('print("no export called")\n')
    return script
