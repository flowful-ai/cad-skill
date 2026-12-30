import base64
import json
import os
import re
import subprocess
import sys

import cadquery as cq
import numpy as np
import pytest
from PIL import Image

import render_assembly
from assembly import PALETTE, export_assembly
from conftest import REPO_ROOT, run

# A 40 mm cup, 20 mm tall with 5 mm walls and floor, and a lid on top.
CUP = (cq.Workplane("XY").box(40, 40, 20, centered=(True, True, False))
       .cut(cq.Workplane("XY", origin=(0, 0, 5)).box(
           30, 30, 20, centered=(True, True, False))))
LID = cq.Workplane("XY").box(40, 40, 4, centered=(True, True, False))


def cup_and_lid():
    asm = cq.Assembly(name="Cup")
    asm.add(CUP, name="cup")
    asm.add(LID, name="lid", loc=cq.Location((0, 0, 20)))
    return asm


def export(tmp_path, asm, **options):
    path = str(tmp_path / "model.assembly.json")
    export_assembly(asm, path, **options)
    return render_assembly.load_assembly(path)


def test_parts_are_placed_and_watertight(tmp_path):
    data = export(tmp_path, cup_and_lid())
    cup, lid = data["parts"]
    cup_mesh, lid_mesh = render_assembly.part_meshes(data)
    assert [cup["name"], lid["name"]] == ["cup", "lid"]
    assert [cup["color"], lid["color"]] == PALETTE[:2]
    assert np.allclose(lid_mesh.bounds, [[-20, -20, 20], [20, 20, 24]])
    assert cup_mesh.is_watertight
    assert cup_mesh.volume == pytest.approx(40 * 40 * 20 - 30 * 30 * 15)


def test_names_and_colors(tmp_path):
    screws = cq.Assembly(name="screws")
    screws.add(LID, name="m3", color=cq.Color(1, 0, 0))
    asm = cq.Assembly().add(CUP).add(screws, name="screws")
    names = [(p["name"], p["color"]) for p in export(tmp_path, asm)["parts"]]
    assert names == [("part 1", PALETTE[0]), ("screws/m3", "#ff0000")]


def test_unnamed_sub_assembly_is_left_out_of_names(tmp_path):
    asm = cq.Assembly().add(CUP, name="cup").add(cq.Assembly().add(LID, name="lid"))
    cup, lid = export(tmp_path, asm, explode={"lid": (0, 0, 9)})["parts"]
    assert (lid["name"], lid["offset"]) == ("lid", [0, 0, 9])


def test_assembly_name_with_a_slash(tmp_path):
    asm = cq.Assembly(name="Box w/ lid").add(CUP, name="cup").add(LID, name="lid")
    data = export(tmp_path, asm, explode={"lid": (0, 0, 9)})
    assert data["title"] == "Box w/ lid"
    assert [p["name"] for p in data["parts"]] == ["cup", "lid"]


def test_no_sections_means_no_sheet(tmp_path):
    data = export(tmp_path, cup_and_lid(), sections=[])
    sheet = tmp_path / "sections.png"
    assert render_assembly.render_sections(data, str(sheet)) is None
    assert not sheet.exists()


def test_export_leaves_the_stl_mesh_alone(tmp_path):
    def triangles(exported_first):
        part = cq.Workplane("XY").cylinder(20, 10).edges().fillet(3)
        if exported_first:
            export(tmp_path, cq.Assembly().add(part))
        path = str(tmp_path / "part.stl")
        cq.exporters.export(part, path, tolerance=0.05, angularTolerance=0.1)
        return os.path.getsize(path)
    assert triangles(True) == triangles(False)


def test_default_section_avoids_a_gap(tmp_path, opengl):
    asm = cq.Assembly().add(LID, name="a", loc=cq.Location((-40, 0, 0)))
    asm.add(LID, name="b", loc=cq.Location((40, 0, 0)))
    assert export(tmp_path, asm)["sections"][0] == ["x", -40]
    data = export(tmp_path, asm, sections=[("x", 0)])
    assert render_section(data, "x", 0)[1] is None
    render_assembly.render_sections(data, str(tmp_path / "gap.png"))


def test_default_explode_lifts_the_lid(tmp_path):
    cup, lid = export(tmp_path, cup_and_lid())["parts"]
    assert lid["offset"][:2] == [0, 0]
    assert lid["offset"][2] > 0 > cup["offset"][2]


def test_explode_moves_only_the_named_parts(tmp_path):
    cup, lid = export(tmp_path, cup_and_lid(), explode={"lid": (0, 0, 30)})["parts"]
    assert cup["offset"] == [0, 0, 0]
    assert lid["offset"] == [0, 0, 30]


def test_explode_moves_a_sub_assembly(tmp_path):
    asm = cq.Assembly(name="all").add(CUP, name="cup")
    asm.add(cup_and_lid(), name="inner")
    parts = export(tmp_path, asm, explode={"inner": (9, 0, 0), "inner/lid": (0, 0, 5)})["parts"]
    assert [p["offset"] for p in parts] == [[0, 0, 0], [9, 0, 0], [9, 0, 5]]


def test_warns_when_parts_stay_inside_each_other(tmp_path, capsys):
    export(tmp_path, cup_and_lid())
    assert capsys.readouterr().err == ""
    core = cq.Workplane("XY").box(10, 10, 20, centered=(True, True, False))
    export(tmp_path, cq.Assembly().add(CUP, name="cup").add(core, name="core"))
    assert "cup, core" in capsys.readouterr().err


@pytest.mark.parametrize("options, message", [
    ({"explode": {"lit": (0, 0, 1)}}, "explode names no part.*lit.*cup"),
    ({"sections": [("w", 0)]}, "axis must be"),
    ({"sections": [("x", 90)]}, "misses the assembly"),
])
def test_bad_options(tmp_path, options, message):
    with pytest.raises(ValueError, match=message):
        export(tmp_path, cup_and_lid(), **options)


def test_path_must_have_the_suffix(tmp_path):
    with pytest.raises(ValueError, match="must end in"):
        export_assembly(cup_and_lid(), str(tmp_path / "model.json"))


def test_page_is_self_contained_and_escaped(tmp_path):
    nasty = '</script><b>&__TITLE__'
    asm = cq.Assembly(name="x").add(CUP, name=nasty)
    data = export(tmp_path, asm, title=nasty)
    page = open(render_assembly.write_html(data, str(tmp_path / "v.html")),
                encoding="utf-8").read()
    assert nasty not in page
    assert "<title>&lt;/script&gt;&lt;b&gt;&amp;__TITLE__</title>" in page
    assert not re.search(r'(src|href)=', page)
    block = re.search(r'id="assembly">(.*?)</script>', page, re.S)[1]
    assert json.loads(block)["parts"][0]["name"] == nasty
    # Every import must resolve inside the page.
    imports = json.loads(re.search(r'importmap">(.*?)</script>', page, re.S)[1])["imports"]
    for url in imports.values():
        source = base64.b64decode(url.split(",", 1)[1]).decode()
        source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
        found = re.findall(r'''from\s*["']([^"']+)["']''', source)
        assert set(found) <= set(imports)


def render_section(data, axis, position):
    meshes = render_assembly.part_meshes(data)
    colors = [render_assembly._rgb(p["color"]) for p in data["parts"]]
    return render_assembly._render_section(meshes, colors, axis, position)


def cut_areas(tmp_path, asm, axis, position):
    """Area in mm2 of each color in a section: one per part, then the overlap."""
    data = export(tmp_path, asm, sections=[(axis, position)])
    image, cut = render_section(data, axis, position)
    pixels = np.asarray(image)
    colors = [[int(p["color"][i:i + 2], 16) for i in (1, 3, 5)] for p in data["parts"]]
    counts = [(abs(pixels.astype(int) - c) <= 1).all(axis=2).sum()
              for c in [*colors, render_assembly.OVERLAP]]
    # The preview camera leaves 15% around the sphere that holds the cut.
    distance = np.hypot(*cut["size"]) / 2 / np.sin(np.radians(17.5)) * 1.15
    mm_per_px = 2 * distance * np.tan(np.radians(17.5)) / render_assembly.PANEL
    assert cut["overlap"] == (counts[-1] > 0)
    return [n * mm_per_px ** 2 for n in counts]


def test_section_fills_the_cut_material(tmp_path, opengl):
    cup, lid, overlap = cut_areas(tmp_path, cup_and_lid(), "x", 0)
    # The dark outline takes a few percent off.
    assert cup == pytest.approx(40 * 20 - 30 * 15, rel=0.06)
    assert lid == pytest.approx(40 * 4, rel=0.06)
    assert overlap == 0


def test_section_shows_a_pin_as_wide_as_its_hole(tmp_path, opengl):
    pin = cq.Workplane("XY").circle(5).extrude(20)
    block = cq.Workplane("XY").box(40, 40, 20, centered=(True, True, False)).cut(pin)
    asm = cq.Assembly().add(block, name="block").add(pin, name="pin")
    _, pin_area, overlap = cut_areas(tmp_path, asm, "x", 0)
    assert pin_area == pytest.approx(10 * 20, rel=0.06)
    assert overlap == 0


def test_section_marks_a_collision(tmp_path, opengl):
    asm = cq.Assembly().add(CUP, name="cup")
    asm.add(LID, name="lid", loc=cq.Location((0, 0, 18)))  # 2 mm into the walls
    assert cut_areas(tmp_path, asm, "x", 0)[2] == pytest.approx(2 * 2 * 5, rel=0.3)


def test_section_fills_overlapping_solids_of_one_part(tmp_path, opengl):
    bar = cq.Workplane("XY").box(10, 40, 10)
    part = bar.add(bar.translate((0, 0, 5)))  # not fused, 5 mm shared
    [area, overlap] = cut_areas(tmp_path, cq.Assembly().add(part), "x", 0)
    assert area == pytest.approx(40 * 15, rel=0.06)
    assert overlap == 0


def test_section_keeps_an_enclosed_void(tmp_path, opengl):
    hollow = cq.Workplane("XY").box(40, 40, 40).cut(cq.Workplane("XY").box(20, 20, 20))
    assert cut_areas(tmp_path, cq.Assembly().add(hollow), "x", 0)[0] == pytest.approx(
        40 * 40 - 20 * 20, rel=0.06)


def test_section_on_a_face_shows_the_part_behind_it(tmp_path, opengl):
    # Both parts have a face exactly on this plane; the cut keeps what is below.
    cup, lid, _ = cut_areas(tmp_path, cup_and_lid(), "z", 20)
    assert cup == pytest.approx(40 * 40 - 30 * 30, rel=0.06)
    assert lid == 0


def test_extra_section_leaves_the_sheets_alone(tmp_path, opengl):
    data = export(tmp_path, cup_and_lid(), sections=[(a, 0.5) for a in "xyxy"])
    sheet = tmp_path / "sheet.png"
    render_assembly.render_sections(data, str(sheet))
    with Image.open(sheet) as image:  # four panels, two to a row
        assert image.width < 3 * render_assembly.PANEL < 2 * image.height

    [source] = tmp_path.glob("*.assembly.json")
    before = set(tmp_path.iterdir())
    script = os.path.join(REPO_ROOT, "render_assembly.py")
    subprocess.run([sys.executable, script, str(source),
                    "--section", "x=1.5"], check=True)
    [made] = set(tmp_path.iterdir()) - before
    assert made.name.endswith("_section_x1.5_preview.png")


@pytest.fixture
def cup_script(tmp_path):
    script = tmp_path / "cup.py"
    script.write_text(
        "import sys\n"
        f"sys.path.insert(0, {REPO_ROOT!r})\n"
        "import cadquery as cq\n"
        "from assembly import export_assembly\n"
        "cup = cq.Workplane('XY').box(10, 10, 10)\n"
        "asm = cq.Assembly(name='Cup').add(cup, name='cup')\n"
        "export_assembly(asm, 'cup.assembly.json')\n"
        "cq.exporters.export(cup, 'cup.stl')\n")
    return script


def test_wrapper_lists_assemblies_without_rendering(cup_script):
    _, data = run(cup_script)
    assert data["success"] is True
    [entry] = data["assemblies"]
    assert entry["data"].endswith("cup.assembly.json")
    assert entry["viewer"] is entry["exploded"] is entry["sections"] is None


def test_wrapper_renders_assemblies(cup_script, opengl):
    _, data = run(cup_script, "--preview")
    [entry] = data["assemblies"]
    assert os.path.exists(entry["viewer"])
    assert data["success"] is True
    assert os.path.exists(entry["exploded"]) and os.path.exists(entry["sections"])
    assert data["viewers"] == [entry["viewer"]]  # none for the STL of its part


def test_wrapper_makes_a_page_without_an_assembly(good_script, opengl):
    assert run(good_script)[1]["viewers"] == []
    _, data = run(good_script, "--preview")
    assert data["success"] is True
    [page] = data["viewers"]
    assert os.path.basename(page) == "good_model_viewer.html"
    with open(page, encoding="utf-8") as f:
        block = re.search(r'id="assembly">(.*?)</script>', f.read(), re.S)[1]
    shown = json.loads(block)
    assert shown["title"] == "Good model"
    [mesh] = render_assembly.part_meshes(shown)
    assert mesh.is_watertight and mesh.volume == pytest.approx(1000)
