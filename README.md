# CAD Skill for Claude Code

[![Tests](https://github.com/flowful-ai/cad-skill/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/flowful-ai/cad-skill/actions/workflows/tests.yml) [![Python 3.11-3.14](https://img.shields.io/badge/python-3.11--3.14-3776AB?logo=python&logoColor=white)](#installation) [![Built with CadQuery](https://img.shields.io/badge/built%20with-CadQuery-2b6cb0)](https://cadquery.readthedocs.io/) [![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-orange)](LICENSE) [![Models on MakerWorld](https://img.shields.io/badge/MakerWorld-models-00ae42)](https://makerworld.com/en/@sercanto)

Describe a part to [Claude Code](https://docs.anthropic.com/en/docs/claude-code) and get a 3D-printable model, checked before it reaches your slicer. You also get the source: a short [CadQuery](https://cadquery.readthedocs.io/) script with every dimension named at the top, so you can edit it, version it and run it again.

<p align="center">
  <img src="docs/magsafe_stand_preview.png" alt="Preview sheet of a MagSafe stand" width="36%">
  <img src="docs/desk_cable_tray_viewer.png" alt="Assembly viewer with two cable tray segments pulled apart and a distance measured between them" width="62%">
</p>

[Installation](#installation) · [Usage](#usage) · [What gets checked](#what-gets-checked) · [Viewer page](#viewer-page) · [Examples](#examples) · [Files](#files)

## Installation

```bash
git clone https://github.com/flowful-ai/cad-skill ~/.claude/skills/parametric-3d-printing
cd ~/.claude/skills/parametric-3d-printing
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt
```

[uv](https://docs.astral.sh/uv/) downloads Python 3.12 if you don't have it.

<details>
<summary>Without uv</summary>

CadQuery needs Python 3.11 to 3.14. With one of those installed, replace the last two lines with these, using your version:

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

</details>

## Usage

Ask Claude Code for the part you need:

> Design a wall mount for an Arduino Uno. I have a Bambu A1 and PETG.

> I need a snap-fit lid for this box, 80 x 60 mm inside.

> Make a 3x2 Gridfinity bin for my label printer.

Claude asks for the dimensions that matter and looks up the ones that are published. It then builds the part in stages, showing you a preview at each one: base shape, features, finish. You end up with an STL, the script, and print settings for that part.

If your request doesn't mention printing or CAD, start it with `/parametric-3d-printing`.

## What gets checked

| Check | What it catches |
|-------|-----------------|
| Watertight mesh | Broken geometry that slicers misread |
| Build volume | Parts too big for your printer, by name (`a1`, `mk4`, `ender3`...) or size |
| Overhangs | Surfaces that may need support, with their position |
| Mating parts | Parts that collide when assembled, or joints loose enough to rattle |
| Preview images | Claude inspects six views of each part, plus cuts through assemblies |

These checks cover geometry, not strength. Test anything that carries weight.

## Viewer page

Every model comes with a viewer page: one HTML file that opens offline. Orbit around the model, cut through it and measure between two points. If it has several parts, you can also pull them apart.

Claude reviews the model as images. For an assembly, those are an exploded view with numbered parts, and cuts through the places that matter. For the cable tray, that means the joint, a screw tab and the side walls. Overlapping parts would show in red.

<p align="center">
  <img src="docs/desk_cable_tray_exploded.png" alt="Cable tray assembled and exploded" width="70%">
  <img src="docs/desk_cable_tray_sections.png" alt="Cuts through the tray joint, a screw tab and the side walls" width="100%">
</p>

## Examples

Some of these are printed and published on [MakerWorld](https://makerworld.com/en/@sercanto).

| | |
|---|---|
| <img src="docs/mx_master3_bin_3x3_preview.png" alt="Gridfinity bin for the MX Master 3" width="400"> | **Gridfinity bin for the MX Master 3**<br>The pocket is traced from a 3D scan of the mouse, then turned to fit a 3x3 grid instead of 4x3. A sloped scoop lets your thumb lift the mouse out.<br>[Script](examples/mx_master3_bin_3x3.py) · [MakerWorld](https://makerworld.com/en/models/3049470-gridfinity-bin-for-logitech-mx-master-3-3x3) |
| <img src="docs/cat_flap_cover_preview.png" alt="Cover plate for a removed cat flap" width="400"> | **Cat flap cover**<br>Sized from two phone photos with a tape measure. The logo in the photo gave the model, and its spec sheet gave the cut-out hidden behind the frame.<br>[Script](examples/cat_flap_cover.py) |
| <img src="docs/desk_cable_tray_preview.png" alt="Under-desk cable tray segment" width="400"> | **Under-desk cable tray**<br>At 400 mm it is too long for a 256 mm bed, so it prints as identical segments that slide together. The script checks the joint before exporting.<br>[Script](examples/desk_cable_tray.py) |
| <img src="docs/screw_jar_exploded.png" alt="Jar with a screw lid, closed and open" width="400"> | **Jar with a screw lid**<br>The lid opens in just under a turn. The script turns it in steps to check that the thread never jams ([cut](docs/screw_jar_sections.png)).<br>[Script](examples/screw_jar.py) |
| <img src="docs/snap_lid_box_exploded.png" alt="Box with a snap lid, closed and open" width="400"> | **Box with a snap lid**<br>A slot frees a strip that bends along its layers when the lid clicks in. The script calculates how far it may bend ([cut](docs/snap_lid_box_sections.png)).<br>[Script](examples/snap_lid_box.py) |
| <img src="docs/multiboard_fan_mount_exploded.png" alt="Multiboard mount for a handheld fan" width="400"> | **Multiboard mount for a handheld fan**<br>Sized from a sketch and caliper photos. The script drops the fan in both ways round, and checks that the mount clicks onto its Multiconnect connectors ([mount alone](docs/multiboard_fan_mount_preview.png)).<br>[Script](examples/multiboard_fan_mount.py) |
| <img src="docs/gridfinity_d110_bin_preview.png" alt="Gridfinity bin for the D110 label printer" width="400"> | **Gridfinity bin for a D110 label printer**<br>A 3x2 cradle made with the bundled Gridfinity generator.<br>[Script](examples/gridfinity_d110_bin.py) |
| <img src="docs/magnet_catch_preview.png" alt="Frame side of a magnetic door catch" width="400"> | **Magnetic door catch**<br>The frame side is shown here; the [door side](docs/magnet_strike_preview.png) is a second part. |
| <img src="docs/iphone13_pro_case_preview.png" alt="iPhone 13 Pro case" width="400"> | **iPhone 13 Pro case** |

The story behind the skill: [I Taught Claude to Design 3D-Printable Parts. Here's How](https://medium.com/@nchourrout/i-taught-claude-to-design-3d-printable-parts-heres-how-675f644af78a).

## Files

<details>
<summary>What each file does</summary>

| File | Purpose |
|------|---------|
| `SKILL.md` | Skill definition and workflow instructions for Claude |
| `gridfinity.py` | Tested Gridfinity bin generator (base profile, stacking lip, magnets, compartments, custom pockets). Vendored next to generated scripts. |
| `mating.py` | Fit check for parts that go together: no collision when assembled, the joint locates instead of rattling, and lids and hinges can move without hitting anything. Vendored next to generated scripts. |
| `threads.py` | Printable screw threads for jars, lids and knobs, as a matching pair. Vendored next to generated scripts. |
| `multiconnect.py` | Slots that hang a part on a Multiboard wall with Multiconnect connectors. They click and print without supports. Vendored next to generated scripts. |
| `mounts.md` | How to design a part that holds an object: model the object, check each step of its use, hang it on a Multiboard. |
| `joints.md` | How to design snap-fits, screw threads and print-in-place hinges. |
| `assembly.py` | Exports a `cq.Assembly` for the viewer: assembled positions, exploded offsets, section planes. Vendored next to generated scripts. |
| `render_assembly.py` | Turns that export, or a single STL, into the viewer page (from `assembly_viewer.html`) and the exploded and section PNGs. |
| `vendor/three/` | [three.js](https://threejs.org/) (MIT), inlined in every viewer page. |
| `outline_from_scan.py` | Extracts a pocket outline from a 3D scan of an object (align, scale, slice, union), ready for `add_polygon_pocket`. |
| `examples/` | Example model scripts: Gridfinity bins (D110 cradle, MX Master 3 diagonal bin), cat flap cover plate, segmented desk cable tray, jar with a screw lid, box with a snap lid, Multiboard fan mount. |
| `preview.py` | Headless STL to 6-view PNG renderer (trimesh + VTK). Use `--strict` to fail on non-watertight meshes. |
| `run_cadquery_model.py` | Subprocess wrapper that runs a CadQuery script, captures errors, optionally renders the preview, checks each part against the printer's build volume (`--bed a1`), reports overhangs that may need support, renders assemblies, and emits a JSON result so Claude can self-correct in a loop. |
| `mesh_io.py` | STL loading with validation (no VTK dependency). Used by the wrapper and converter. |
| `stl_to_3mf.py` | Standalone STL to 3MF converter for Bambu Studio / PrusaSlicer. |
| `design-review.md` | Visual inspection checklist and printability analysis |
| `requirements.txt` | Pinned dependency versions |

</details>

To run the tests: `uv pip install pytest && python -m pytest`.

## License

The skill and scripts are licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). Free to use, modify, and distribute for noncommercial purposes. three.js in `vendor/three/` keeps its own [MIT license](vendor/three/LICENSE).

---

Created by [Nicolas Chourrout](https://github.com/nchourrout) from [Flowful.ai](https://flowful.ai)
