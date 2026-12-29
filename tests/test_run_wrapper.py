import json
import os
import subprocess
import sys

import pytest

import run_cadquery_model

WRAPPER = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "run_cadquery_model.py",
)


def run(script_path, *extra_args):
    result = subprocess.run(
        [sys.executable, WRAPPER, str(script_path), *extra_args],
        capture_output=True, text=True,
    )
    data = json.loads(result.stdout) if result.stdout.strip() else None
    return result.returncode, data


def test_happy_path(good_script):
    rc, data = run(good_script)
    assert rc == 0
    assert data["success"] is True
    assert len(data["stls"]) == 1
    assert data["stl"].endswith("good_model.stl")
    assert data["returncode"] == 0


def test_strict_watertight(good_script):
    rc, data = run(good_script, "--strict")
    assert rc == 0
    assert data["success"] is True
    assert data["watertight"] is True


def test_strict_empty_fails(empty_script):
    rc, data = run(empty_script, "--strict")
    assert rc == 1
    assert data["success"] is False
    assert "No STL files produced" in data["stderr"]


def test_bad_script_traceback(bad_script):
    rc, data = run(bad_script)
    assert rc == 1
    assert data["success"] is False
    assert "Traceback" in data["stderr"] or "Error" in data["stderr"]


def test_json_shape_keys(good_script):
    """All documented keys must be present in every response."""
    _, data = run(good_script)
    expected = {
        "success", "script", "stls", "stl", "previews", "preview",
        "threemfs", "threemf", "steps", "step", "watertight",
        "bboxes", "fits_bed", "overhangs", "stdout", "stderr", "returncode",
    }
    assert expected.issubset(data.keys())


def test_step_discovered(step_script):
    rc, data = run(step_script)
    assert rc == 0
    assert data["success"] is True
    assert len(data["steps"]) == 1
    assert data["step"].endswith("step_model.step")
    # STL is still discovered alongside the STEP.
    assert data["stl"].endswith("step_model.stl")


def test_preview_renders_png(good_script):
    rc, data = run(good_script, "--preview")
    if os.name == "nt" and "OpenGL 2.0 is required" in data["stderr"]:
        pytest.skip("no GPU driver, as on GitHub's Windows runners")
    assert rc == 0, data["stderr"]
    assert len(data["previews"]) == 1
    assert os.path.exists(data["previews"][0])
    assert data["preview"].endswith("_preview.png")


def test_bed_fits(good_script):
    rc, data = run(good_script, "--bed", "a1")
    assert rc == 0
    assert data["fits_bed"] is True
    assert data["bboxes"] == [[10.0, 10.0, 10.0]]


def test_bed_too_small_fails(good_script):
    rc, data = run(good_script, "--bed", "15x15x15")
    assert rc == 1
    assert data["success"] is False
    assert data["fits_bed"] is False
    assert "Does not fit the bed" in data["stderr"]
    # The misfit is still measured.
    assert data["bboxes"] == [[10.0, 10.0, 10.0]]


def test_bed_without_stl_fails(empty_script):
    rc, data = run(empty_script, "--bed", "a1")
    assert rc == 1
    assert "No STL files produced" in data["stderr"]


def test_bed_unknown_printer_is_usage_error(good_script):
    result = subprocess.run(
        [sys.executable, WRAPPER, str(good_script), "--bed", "nope"],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert "a1mini" in result.stderr


def test_bed_empty_string_is_usage_error(good_script):
    result = subprocess.run(
        [sys.executable, WRAPPER, str(good_script), "--bed", ""],
        capture_output=True, text=True,
    )
    assert result.returncode == 2


def test_strict_and_bed_report_both_problems(tmp_path):
    """A non-watertight part that is also too big gets both errors in one run."""
    script = tmp_path / "open_big.py"
    script.write_text(
        "import trimesh\n"
        "m = trimesh.creation.box((300, 10, 10))\n"
        "m.update_faces([i for i in range(len(m.faces)) if i != 0])\n"
        "m.export('open_big.stl')\n"
    )
    rc, data = run(script, "--strict", "--bed", "a1")
    assert rc == 1
    assert data["watertight"] is False
    assert data["fits_bed"] is False
    assert "not watertight" in data["stderr"]
    assert "Does not fit the bed" in data["stderr"]


def test_overhangs_reported_per_stl(good_script):
    rc, data = run(good_script, "--strict")
    assert rc == 0
    assert data["overhangs"] == [
        {"stl": data["stl"], "area_mm2": 0, "regions": []}]


def run_model(script, os_name):
    return subprocess.run(
        run_cadquery_model._model_command(str(script), os_name=os_name),
        capture_output=True, text=True, cwd=str(script.parent),
    )


def test_windows_run_survives_crash_at_interpreter_shutdown(tmp_path):
    """An abort during module teardown stands in for cadquery #1911."""
    script = tmp_path / "crash.py"
    script.write_text(
        "import atexit, os, sys\n"
        "class Crash:\n"
        "    def __del__(self, abort=os.abort): abort()\n"
        "sys.crash = Crash()\n"
        "atexit.register(print, 'handler ran')\n"
        "print('exported')\n"
    )
    assert run_model(script, "posix").returncode != 0
    proc = run_model(script, "nt")
    assert proc.returncode == 0
    assert proc.stdout == "exported\nhandler ran\n"


@pytest.mark.parametrize("body", [
    "import sys, helper; print(__name__, sys.argv, __file__, helper.X)",
    "import sys; sys.exit()",
    "import sys; sys.exit(7)",
    "import sys; sys.exit('no fit')",
    "def f():\n    raise ValueError('bad radius')\nf()",
    "import sys; sys.exit(True)",
    "def broken(:",
])
def test_windows_run_matches_direct_run(tmp_path, body):
    (tmp_path / "helper.py").write_text("X = 1\n")
    script = tmp_path / "model.py"
    script.write_text(body + "\n")
    direct, windows = run_model(script, "posix"), run_model(script, "nt")
    assert windows.returncode == direct.returncode
    assert windows.stdout == direct.stdout
    # Tracebacks carry a few extra runpy frames; the error itself is the same.
    assert windows.stderr.splitlines()[-1:] == direct.stderr.splitlines()[-1:]


def test_windows_run_finishes_open_files_and_threads(tmp_path):
    """os._exit alone would drop both, and still report success."""
    script = tmp_path / "model.py"
    script.write_text(
        "import threading, time\n"
        "from concurrent.futures import ThreadPoolExecutor\n"
        "def write(name):\n"
        "    time.sleep(0.2)\n"
        "    globals()[name] = open(name, 'w')\n"
        "    globals()[name].write('done')\n"
        "write('main.txt')\n"
        "threading.Thread(target=write, args=('thread.txt',)).start()\n"
        "ThreadPoolExecutor().submit(write, 'pool.txt')\n"
    )
    assert run_model(script, "nt").returncode == 0
    for name in ("main.txt", "thread.txt", "pool.txt"):
        assert (tmp_path / name).read_text() == "done"
