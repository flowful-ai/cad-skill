---
name: parametric-3d-printing
description: "Use this skill when the user wants to design a 3D-printable physical object they intend to manufacture. Triggers: any mention of '3D print', 'STL', 'parametric model', 'Gridfinity', 'Multiboard', 'Multiconnect', 'enclosure', 'bracket', 'mount', 'case', 'housing', 'CadQuery', 'OpenSCAD', or a specific FDM printer (Bambu Lab, Prusa, Ender); questions about print-friendly design, snap-fits, tolerances, or wall thickness; and requests for functional parts like Arduino enclosures, cable organizers, wall mounts, adapters, or mechanical components. Also fires when the user describes a real physical object to make, provided the goal is to manufacture it. Do NOT use for: 3D rendering, animation, game assets, digital-only art, photogrammetry, sculpting, editing an existing STL file the user already has, or any 3D work that is not heading toward a printer."
---

# Parametric 3D Printing with CadQuery

## Overview

This skill generates parametric 3D models using **CadQuery** (Python) and exports them as STL files ready for slicing. CadQuery is preferred because it installs via pip, has a Pythonic API, and handles complex geometry (fillets, chamfers, booleans, assemblies) better than alternatives.

## Setup

CadQuery requires Python 3.11-3.14. Run from this skill's directory. With [uv](https://docs.astral.sh/uv/), which downloads Python 3.12 if the machine lacks it:

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt
```

Without uv, when Python 3.11-3.14 is already installed (use its version in the first command):

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

CadQuery uses the OpenCASCADE kernel under the hood. trimesh, VTK, Pillow, and numpy are used for the preview-analyze-iterate loop; lxml is required by the 3MF writer (`stl_to_3mf.py`). No display server is needed; VTK renders offscreen, on the GPU or in software.

**If CadQuery fails to install** (OCC kernel build errors), try:
```bash
# Option 1: Use conda (CadQuery's officially recommended method)
conda install -c cadquery -c conda-forge cadquery

# Option 2: Use the pre-built wheels
pip install cadquery --find-links https://github.com/CadQuery/CadQuery/releases
```

## Real-World Dimension Research

When designing objects that interface with real products (phones, chargers, PCBs, connectors, etc.), **use web search to find accurate dimensions** before writing any geometry code. Don't guess or use approximate values. Even 1-2mm off can make a part unusable.

**What to research:**
- Connector/port dimensions (USB-C: 8.4 x 2.6mm opening, Lightning, barrel jacks)
- Device dimensions (phone width/thickness, PCB footprints, charger puck diameters)
- Mounting hole patterns and screw sizes (M2.5, M3, etc.)
- Standard component specs (MagSafe puck: 56mm diameter, 5.6mm thick)
- Cable bend radii and strain relief requirements

**How to use it:**
1. Search for "[product] dimensions mm" or "[component] datasheet"
2. Cross-reference at least 2 sources when precision matters
3. Add the sourced dimensions as comments in the PARAMETERS section:
   ```python
   # MagSafe puck dimensions (source: Apple spec + iFixit teardown)
   puck_diameter = 56.0    # mm
   puck_thickness = 5.6    # mm
   ```
4. When in doubt, add 0.3-0.5mm clearance to external dimensions

**Good sources:** the maker's mechanical drawing (often a PDF), then open-source CAD libraries such as NopSCADlib for boards and connectors. For a cable opening, fit the plastic body of the plug, not just its metal tip.

**When nothing is published:** take the largest value the sources allow, add margin, make it a named parameter with a comment that says it is an estimate, and tell the user which dimension to measure before printing.

This is especially important for: phone cases/stands, charger mounts, PCB enclosures, cable management, adapter fittings, and anything that clips onto or wraps around an existing product.

### Measuring from photos

When the thing to fit is in the user's home (a hole, a frame, a pipe), ask for a photo with a tape measure laid across it, one per axis. A photo often answers more than the number:

- **Read the tape where the object ends**, not where the hook sits. The hook is zero; check the hook is actually on the object's edge.
- **Read the brand and model off the object** (moulded logos, labels). A product that matches the measured size gives you the spec sheet values for hidden dimensions, like the cut-out behind a frame. Use the measurement to confirm the model, and the spec for what the tape can't reach.
- **Look at the surroundings**: distance to a floor, hinge or wall, paint shadows of an older fitting, existing screw holes. They bound how far the part can extend.
- **Ask to see every side, the underside too.** Vents, ports, buttons and strap holes hide there, and a holder must not cover them.
- **Reading calipers**: zoom into the scale and read where the *zero of the sliding scale* points, not the edge of the slider. Check what the jaws touch: if they rest on pads, screws or ribs, the reading already includes them, so don't add them again.
- **Ask for the one measurement only the user can take** (the hole once the old part is off, a door thickness) and keep that dimension a named parameter so it can be corrected before printing.

## Core Workflow

1. **Gather requirements** (see Requirements Gathering below)
2. **Research dimensions** of any real-world products involved (see above)
3. **Phase 1, Base shape**: Build outer shell, preview, get user feedback
4. **Phase 2, Features**: Add functional details, preview, get user feedback
5. **Phase 3, Final delivery**: Fillets, cleanup, final preview + STL + print recommendations
6. **Offer parameter tweaks** after delivery

This is a **collaborative, show-as-you-go** process. Do NOT disappear and come back with a finished model. Show the user your progress at each phase and incorporate their feedback before moving on.

## Requirements Gathering

Before writing any code, walk through these topics with the user **conversationally**. Don't dump all questions at once. Ask the most important ones first, then follow up based on answers. Use reasonable defaults when the user doesn't specify.

**What is it?**
Object type, purpose, what it holds/protects/attaches to. Get a clear mental model of the object before anything else.

**Critical dimensions**
Must-fit measurements, like PCB size, phone width, screw spacing, diameter of the thing it wraps around, etc. These are non-negotiable and drive everything else.

**Mounting & attachment**
How does it connect to things? Screws (what size?), snap-fit, adhesive tape, magnets, freestanding on a desk? This affects wall thickness, boss placement, and overall structure.

**Printer & material**
What printer do they have? (Bambu, Prusa, Ender, etc.) Nozzle size? Material (PLA, PETG, TPU)? This directly affects tolerances, minimum feature sizes, and design constraints. Defaults: 0.4mm nozzle, PLA, 0.2mm layer height. The printer also sets the **build volume**: pass it to the run wrapper with `--bed` (see below) as soon as the part is larger than about 150mm, so an oversized part fails in the loop instead of in the slicer.

**Functional needs**
Ventilation/airflow, water resistance, cable routing, access panels, visibility windows, stacking, weight limits. Ask only what's relevant to the object.

**Aesthetic preferences**
Rounded vs sharp edges, minimal vs industrial look, color considerations (affects visibility of layer lines). Ask briefly. Most users care more about function than form.

Start with the first two (what + dimensions), then ask about mounting and material if relevant. Only ask about aesthetics if the user seems to care or if it affects structural choices.

When a question tool is available, ask the questions that change the design in one batch, each with the typical answers as options (common product sizes from your research, the usual mounting methods). Users answer a list of concrete options faster than open questions, and "Other" still lets them type a measurement.

## Progressive Preview Workflow

Build the model in phases. At each phase, export an STL, render a preview, self-review it, then **show it to the user and ask for feedback** before proceeding. This catches problems early and keeps the user involved.

### Preview recipe (use at every phase)

**One-shot (run script + render + parse result as JSON):**
```bash
python3 run_cadquery_model.py model.py --preview --strict --bed a1
```
This executes `model.py`, finds the STL it wrote, renders the multi-view preview, and emits a JSON result with `success`, `stdout`, `stderr`, `stl`, `preview`, `viewers`, `watertight`, `bboxes` (measured X/Y/Z of each STL, in mm), `overhangs` (surfaces of each STL that may need support, with their position), `assemblies` (see Multi-Part Models) and `fits_bed`. With `--strict`, a non-watertight mesh is a hard failure. With `--bed`, a part that does not fit the build volume (90° rotation allowed, 5mm kept free per side) is a hard failure; it takes a printer name (`a1`, `a1mini`, `p1s`, `x1c`, `h2d`, `mk4`, `mini`, `core1`, `ender3`, `k1`, full list in `mesh_io.PRINTER_BEDS`) or `WxDxH` in mm. Use this as the default loop: if `success` is false, read the `stderr` field to fix the CadQuery script, then re-run. Compare `bboxes` with the dimensions you meant to build, and check each region in `overhangs` against "Overhang Detection" in `design-review.md`.

**Rendering only (when the STL already exists):**
```bash
python3 preview.py model.stl preview.png --views multi
```

The images are for you to check, the page in `viewers` is for the user: one HTML file per model that opens offline in a browser, to orbit, cut and measure. View the preview image, self-review it against the checklist in `design-review.md`, and fix any issues you spot **before** showing it to the user.

---

### Phase 1: Base Shape

Build the basic outer form: overall dimensions, shell/walls, bottom plate. No cutouts, no fillets, no details yet.

1. Write the script with parameters and basic geometry
2. Export STL and render preview
3. Self-review: Does the shape and size look right? Is the bottom flat for printing?
4. **Show the preview to the user**: "Here's the basic shape. Does this look right before I add details?" Include key dimensions.
5. Wait for feedback. If the user wants changes, iterate here before moving on.

### Phase 2: Features

Add functional details: holes, cutouts, mounting bosses, cable slots, ventilation, snap-fits, internal structures.

1. Add features to the script
2. Export STL and render preview
3. Self-review: Are all features visible? Do booleans look clean? Are holes in the right positions?
4. **Show the preview to the user**: "I've added [list features]. Anything to change before I finalize?"
5. Wait for feedback. Iterate if needed.

### Phase 3: Final Delivery

Apply finishing touches: fillets, chamfers, edge cleanup. Do a full printability review.

1. Add fillets/chamfers (largest radius first, apply after shell)
2. Export final STL and render preview
3. **Full self-review** using the complete checklist from `design-review.md`: visual inspection, dimensional verification, printability analysis
4. Fix any issues found, re-export if needed
5. **Deliver to the user**: final STL + preview image + viewer page + print recommendations (orientation, supports, infill, material notes)

---

**Important:** Do NOT skip phases or combine them unless the model is very simple (e.g., a flat bracket with two holes). For anything with enclosed geometry, multiple features, or tight tolerances, follow all three phases.

Read `design-review.md` for the full visual inspection checklist, dimensional verification code, and printability analysis helpers.

### Print Recommendations (final delivery)

When you deliver the final STL, always include a one-line slicer recipe plus a short rationale. Bambu Studio, PrusaSlicer, and OrcaSlicer already set sensible defaults from their filament + process presets, so **do not restate every slicer option**. Only tell the user what matters for *this* model: material, layer height, walls, infill, supports, and orientation. Tweak from the baseline below only when the model needs it.

**Baseline recipe (0.4mm nozzle, typical FDM):**
> PLA, 0.2mm layer, 2 walls, 15% gyroid infill, no supports, orientation: flat side on bed.

**When to deviate from the baseline:**
- **Load-bearing brackets / hooks / hinges**: bump infill to 25-40%, 3-4 walls, consider PETG over PLA for toughness.
- **Thin decorative walls or vases**: 0 infill, vase mode or 1 wall.
- **Tall narrow parts**: add a brim for bed adhesion.
- **Large flat parts (plates, panels over ~150mm)**: corners lift as PLA cools. Brim or mouse ears, PETG if the room is cold, and stiffen with ribs instead of a thicker plate (a thick solid plate warps harder and costs more filament).
- **Flexible parts (gaskets, grips)**: TPU 95A, 0.2mm layer, slower speed, no supports.
- **Functional overhangs the geometry can't avoid**: tree supports, or call them out so the user knows.
- **Outdoor / hot environments**: PETG or ASA, not PLA.
- **Food / skin contact**: call out that FDM parts are not food-safe and recommend a food-safe coating.

**Format at delivery time:**
```
Print settings: PLA, 0.2mm layer, 2 walls, 15% gyroid infill, no supports.
Orientation: place flat back side on the bed (front face up).
Why: the case has no overhangs above 45°, and 15% infill is plenty for a
TPU-adjacent protective shell.
```

Keep it to ~3 lines. Never dump every slicer setting; the slicer already knows.

## Script Template

ALWAYS structure scripts like this:

```python
import cadquery as cq

# ============================================================
# PARAMETERS - Edit these to customize the model
# ============================================================
# Overall dimensions
width = 60.0        # mm - outer width
depth = 40.0        # mm - outer depth  
height = 25.0       # mm - outer height

# Wall and structural
wall = 2.0          # mm - wall thickness (min 1.2 for FDM)
corner_r = 2.0      # mm - corner fillet radius

# Tolerances
fit_clearance = 0.3 # mm - gap per side between parts (adjust per printer)

# ============================================================
# MODEL
# ============================================================
result = (
    cq.Workplane("XY")
    .box(width, depth, height, centered=(True, True, False))
    # ... build geometry using parameters above (bottom at Z=0)
)

# ============================================================
# EXPORT
# ============================================================
# Use tolerance=0.01, angularTolerance=0.1 for consistent tessellation
# across models. Defaults give coarser, wildly variable STL sizes.
cq.exporters.export(result, "output.stl",
                    tolerance=0.01, angularTolerance=0.1)
print(f"Exported: {width}x{depth}x{height}mm")
```

## Key Rules

### Parameters First
- ALL dimensions go in the PARAMETERS section at the top
- Use descriptive names: `screw_hole_d`, not `d1`
- Add units in comments (always mm)
- Group related parameters with blank lines and section comments

### Print-Friendly Defaults
Key FDM design defaults:

| Property | Minimum | Recommended |
|----------|---------|-------------|
| Wall thickness | 1.2mm | 2.0mm |
| Layer height | 0.08mm | 0.2mm |
| Clearance, per side | 0.2mm | 0.3mm |
| Press-fit interference, on the diameter | 0.1mm | 0.15mm |
| Min feature size | 0.4mm (nozzle) | 0.8mm |
| Fillet radius (bottom) | 0.5mm | 1.0mm |
| Bridge span | - | < 20mm unsupported |
| Overhang angle | - | < 45 degrees from vertical |

**Material-specific adjustments:** TPU needs larger clearances (~0.5mm) due to flex. PETG is stickier, so add +0.1mm to fit clearances. ABS shrinks ~0.5-0.7%, so scale critical dimensions up slightly. When in doubt, print a small test piece first.

### Orientation Awareness
- Design with print orientation in mind
- Flat bottom surfaces print best
- Avoid supports when possible by designing around overhangs
- Add chamfers to bottom edges instead of fillets (fillets need supports)
- Comment the intended print orientation in the script
- Point the front of the object towards Y-. The previews look from there, and "Front" and "Isometric" show the back otherwise

### CadQuery Patterns

Common patterns to know:

**Hollow enclosure (boolean subtraction, preferred):**
```python
outer = (
    cq.Workplane("XY")
    .box(width, depth, height, centered=(True, True, False))
    .edges("|Z").fillet(corner_r)
)
inner = (
    cq.Workplane("XY")
    .workplane(offset=floor_t)
    .box(width - 2*wall, depth - 2*wall, height, centered=(True, True, False))
    .edges("|Z").fillet(max(0.1, corner_r - wall))
)
result = outer.cut(inner)
```

**Screw boss:**
```python
.pushPoints([(x, y)])
.circle(boss_od / 2).extrude(boss_h)
.pushPoints([(x, y)])
.hole(screw_d + fit_clearance)  # on the diameter: enough for a screw
```

**Snap-fits, screw threads, hinges:** read `joints.md` first. It has the clearances, the strain limits, the bundled `threads.py`, and what breaks in print.

**Ventilation grid:**
```python
.pushPoints(vent_positions)
.slot2D(slot_l, slot_w).cutThruAll()
```

**Adhesive-mounted cover or panel (VHB tape):**
- Leave a flat, unbroken contact band at least 20mm wide where the tape goes; VHB rolls are 12, 19 or 25mm wide. No ribs, text or chamfers inside that band.
- Tape holds well in peel and tension but creeps under a constant sideways load. When the part covers a hole, add a hollow **locating plug** on the back that drops into the hole with 1-1.5mm clearance per side: it centres the part while the tape is applied and takes any knock sideways. Keep its depth under half the substrate thickness if a twin part goes on the other side.
- Print the visible face down on the bed for the smoothest finish, with a small chamfer on that edge (fillets on the bed edge need supports).
- See `examples/cat_flap_cover.py`.

Other patterns: mounting brackets, cable routing channels, text/labels (`.text()`), multi-part assemblies with alignment pins.

### Common Pitfalls

- **Hollowing: prefer boolean subtraction over `.shell()`**. `.shell()` is fragile. It fails on tapered bodies, lofted shapes, unions of multiple primitives, and anything with many fillets. The reliable pattern is:
  ```python
  outer = cq.Workplane("XY").box(w, d, h, centered=(True, True, False)).edges("|Z").fillet(corner_r)
  inner = (
      cq.Workplane("XY")
      .workplane(offset=floor_t)
      .box(w - 2*wall, d - 2*wall, h, centered=(True, True, False))
      .edges("|Z").fillet(max(0.1, corner_r - wall))
  )
  result = outer.cut(inner)
  ```
  Only reach for `.shell()` when the body is a single simple primitive (one `.box()` or `.cylinder()`) with a uniform wall thickness on all sides. If in doubt, use boolean subtraction.
- **Build order: fillet → cut, not cut → fillet**. Apply fillets while the geometry is still a clean primitive. Once you have cut holes/slots/pockets into a body, filleting the resulting edges often fails or produces bad geometry. Same rule for chamfers.
- **Fillet failures**: Apply fillets from largest to smallest radius. **Do not wrap fillets in `try/except` to silently shrink the radius.** A fillet failure means the geometry or the radius is wrong; find the root cause (too-large radius, wall thinner than radius, adjacent faces that the fillet would degenerate) and fix that.
- **Silently invalid solids**: a chamfer as large as the fillet next to it (1mm fillet, 2mm chamfer) can return a broken solid without an error, and a later cut can then delete the whole part. Keep the chamfer smaller than the fillet. End each part with `assert part.val().isValid() and part.solids().size() == 1`, which also catches loose pieces.
- **Zero-thickness geometry**: Ensure boolean operations don't create infinitely thin walls. Add a small epsilon (0.01mm) when cutting bodies that are meant to pass just through a surface.
- **Coordinate system**: CadQuery centers geometry at origin by default. Use `centered=(True, True, False)` on `.box()` to place the bottom at Z=0 so `.faces("<Z")` is always the print bed.
- **Hole direction**: `.hole()` cuts through the entire part by default. Use `.cboreHole()` or `.cskHole()` for counterbore/countersink.
- **Taper direction**: In `.extrude(taper=angle)`, a **positive** taper angle narrows the shape (draft inward), **negative** flares it outward. This is opposite to what many people expect.
- **Loft is fragile**: `.loft()` fails on many cross-section combinations. Prefer `.extrude(taper=angle)` when transitioning between a shape and a scaled version of itself. Only use `.loft()` when you need to transition between genuinely different profiles (e.g., circle to rectangle), or to flare a polygon outward, such as the lead-in of a hex socket: a negative taper rounds its corners.
- **Export errors / non-watertight STL**: If export fails or the preview reports a non-watertight mesh, the geometry is invalid (usually self-intersecting booleans or zero-thickness faces). Fix the cause, don't paper over it. Run `python3 preview.py model.stl --strict` to fail loudly on non-watertight output.

## Export

```python
# STL (for slicing) - always set tolerance + angularTolerance for
# consistent tessellation. Defaults produce variable file sizes and
# over-tessellated glyphs on text features.
cq.exporters.export(result, "model.stl",
                    tolerance=0.01, angularTolerance=0.1)

# STEP (for further CAD editing)
cq.exporters.export(result, "model.step")
```

Always export STL for printing. Optionally export STEP if the user might want to edit in Fusion 360 or similar.

## Multi-Part Models

For models with multiple parts (e.g., enclosure + lid):

```python
# Export each part separately
cq.exporters.export(body, "enclosure_body.stl")
cq.exporters.export(lid, "enclosure_lid.stl")
```

Name files descriptively so the user knows which part is which.

**Check how the parts mate before printing them.** A preview shows each part alone, so it can't catch a lid that collides with its box or a joint too loose to hold. Copy the bundled `mating.py` next to the script, place the parts in their assembled position (don't export that) and call `check_mating`:

```python
from mating import check_mating

# Raises MatingError if the lid collides with the box, or if a shift of
# clearance + 0.1mm along X or Y doesn't hit anything (the lid rattles).
check_mating(box, lid.translate((0, 0, box_h)), clearance=fit_clearance,
             axes=("x", "y"))
```

List only the axes the joint itself must hold. Leave out an axis that screws, glue or gravity take care of.

This tests the assembled position and small straight shifts from it. It cannot tell whether the lid can get there. When a part has to slide past something, turn, tilt or swing, also run it through the movement:

```python
from mating import check_motion

# The lid without its clips, which have to bend: slides in from 6mm above.
check_motion(box, lid_without_clips, lambda p, z: p.translate((0, 0, z)),
             steps=range(0, 7))
```

**Show the parts together.** For any model with two or more parts, also copy the bundled `assembly.py` next to the script and declare the assembled position with `cq.Assembly`:

```python
from assembly import export_assembly

asm = cq.Assembly(name="Sensor box")
asm.add(box, name="box")
asm.add(pcb, name="pcb", loc=cq.Location((0, 0, standoff_h)))
asm.add(lid, name="lid", loc=cq.Location((0, 0, box_h)))
export_assembly(asm, "sensor_box.assembly.json",
                explode={"pcb": (0, 0, 35), "lid": (0, 0, 60)},
                sections=[("x", 0), ("y", screw_y)])
```

- Include bought parts (PCB, screws, magnets, the phone) as simple solids, so you can see that they fit. They need no STL. Cut a screw out of the wall or desk it goes into, or the overlap shows red.
- `explode` is how far each part moves, in mm, in the direction it comes off. Without it parts spread from the middle, which suits a stack but pulls screws out sideways. Lift contents out of their container too, or its walls hide them.
- `sections` are the planes worth checking: through each joint, screw boss and clip. Without it, the middle of each axis.

With `--preview`, each entry of `assemblies` in the JSON then has:
- `exploded` and `sections`: two PNG sheets. **View both** and check them against "Assemblies" in `design-review.md`.
- `viewer`: the page for the user, here with all parts in place and an explode slider. **Give it to the user** with the previews, and suggest what to look at ("drag the X section to see the clip").

To cut somewhere else without editing the script: `python3 render_assembly.py sensor_box.assembly.json --section x=12.5`. It writes a PNG of its own and leaves the other files alone.

The sections only show the planes you cut. `check_mating` tests the whole volume of the assembled position, so keep using both.

### Parts larger than the bed

When `--bed` rejects a part, try in this order:
1. **Rotate it** in the script (stand it on end, or turn it diagonally with `.rotate()`): the wrapper only tries the part as exported and turned 90°.
2. **Split it into identical segments** where the shape repeats (trays, rails, shelves): one script, one STL, print it N times. Each segment should mount on its own so the joint only aligns; joints that carry load need screws or a dovetail.
3. **Split at a natural seam** otherwise, and join with alignment pins (pin + hole with 0.2mm clearance) plus glue or screws.

Put the joint where it prints without supports (vertical cheeks, butt ends), and run the mating check above on it. See `examples/desk_cable_tray.py`.

## Holders, Mounts and Docks

For a part that holds a real object, the object is half of the design.

**Model the object, not a box of its size.** Build a stand-in from the photos: main body, corners, anything that sticks out (pads, buttons, nozzle), and every opening (vents, ports, strap holes). Measured dimensions go in one parameter group and guesses in another. Use it in the fit checks and add it to the assembly, so the user recognises their object in the viewer. See `examples/multiboard_fan_mount.py`.

**Go through how it is used**, and turn each step into a check in the script or an answer you can give:

| Step | Question | Check |
|------|----------|-------|
| Put in, take out | Does the widest part pass, also turned around if the user may do that? | `check_motion` |
| Knock | Does it stay in when pushed from the side or the front? | `check_mating` |
| Hard tug | Pulled out quickly, does the holder stay on the wall? Gravity alone does not count. | snap, screw or tape on the holder, `overlap` with the part moved 1mm |
| Grip | Can the hand reach the handle? Cut the front low in the middle and keep the corners. | the assembled preview |
| Plugged in | Are ports, buttons, vents and the strap hole free while it sits there? | the assembled preview |
| Hang it up | Can the holder reach its fasteners, and is there room to slide it on? | `check_motion` |

Hold the object by its measured part. Walls beside a narrower part of it add plastic, not support.

### Multiboard walls

For a part that hangs on a Multiboard, **use the bundled `multiconnect.py`; don't model the slots by hand**. Copy it next to the script:

```python
from multiconnect import ABOVE, BACK_T, connectors, cut_slots, slot_positions

xs = slot_positions(width)          # slots 25mm apart, centred
z = back_h - 3 - ABOVE              # height of the connectors
part = cut_slots(part, xs, z)       # last; back flat on Y=0, part at Y-
```

- Make the back `BACK_T` (6.5mm) thick and at least 28mm high: 10mm below the connectors, 16mm above. Print it upright, without supports.
- The slots click (Multiconnect v2) and take v1 connectors too. For the fit checks, cut the same part with `snap=False`: the snap overlaps the connector on purpose.
- `connectors(xs, z)` returns stand-ins for the checks and the viewer. Tell the user to get one connector per slot; they are not part of the print.
- Ask which connector the user has. Multipoint and plain snaps need another back.

## Gridfinity Bins

For any Gridfinity request (bins, inserts, cradles for the 42mm modular grid system), **use the bundled `gridfinity.py` module; never hand-roll the base profile**. The module is tested, spec-compatible (base profile, stacking lip, 6x2mm magnet bores, M3 screw holes on the 26mm square), and validates parameters with actionable errors.

**Workflow:**
1. Copy `gridfinity.py` from this skill's directory next to the model script (it is a vendored module; generated scripts must stay runnable standalone).
2. Build with the `GridfinityBin` API:

```python
import cadquery as cq
from gridfinity import GridfinityBin

bin = GridfinityBin(grid_x=3, grid_y=2, height_units=3,
                    stacking_lip=True, magnets=False)
bin.add_pocket(length=88.6, width=72.6, corner_r=(12.0, 1.0))  # cradle
# or: bin.add_compartments(cols=3, rows=2, scoop_r=6, label_tab=True)
# or: bin.add_polygon_pocket(points, depth=15, clearance=0.3)
# or: bin.add_cylinder_pocket(diameter=22, center=(42, 27),  # finger well; overlapping pockets merge
#         tilt=35, tilt_dir=(-1, 0), round_bottom=True)      # smooth angled thumb scoop
# or: bin.add_finger_notch(side="+Y", width=20, offset=40)   # offset slides it along the wall
result = bin.build()
cq.exporters.export(result, "my_bin.stl", tolerance=0.01, angularTolerance=0.1)
print(bin.summary())
```

**Cheat sheet:**
- Spec constants: grid pitch 42mm, height unit 7mm. Every derived number (footprint, lip height, floor Z, usable cavity depth) is exposed on the builder: `bin.outer_w`, `bin.outer_d`, `bin.total_h`, `bin.floor_z`, `bin.max_depth`, and `bin.summary()` prints them all. Read those instead of recomputing.
- Sizing an object pocket: add 0.3mm per side fit clearance, plus ~1mm per side if the object must drop in and out easily.
- Pocket matching a real object's shape: `outline_from_scan.py` extracts the max cross-section outline from an STL scan of the object (align, scale to spec dims, slice, union), ready for `add_polygon_pocket`.
- Height choice: whatever holds the contents; the contents may protrude above the rim (see `examples/gridfinity_d110_bin.py`).
- `magnets=True` needs a magnetic baseplate; skip it for drawer bins.

The builder raises `GridfinityError` with a specific message when a pocket is too big, a wall too thin, or the floor too shallow for screws (a few checks fire in the `add_*` calls, the rest in `build()`). Fix the parameters; do not bypass the validation.

If the user asks for something the module does not cover (baseplates, odd lips), fall back to custom geometry but keep the spec constants from `gridfinity.py` as the source of truth. When delivering a release, ship `gridfinity.py` alongside the model script.

## Parameter Adjustment Offer

After delivering the final model, **always present the key parameters as a summary table** and offer to tweak them. This lets the user fine-tune without re-explaining the whole design.

Example:
```
Here's your final model! Current parameters:

| Parameter       | Value  |
|----------------|--------|
| Width          | 90 mm  |
| Depth          | 65 mm  |
| Height         | 30 mm  |
| Wall thickness | 4 mm   |
| Cable slot     | 18 mm  |
| Corner radius  | 3 mm   |
| Fit clearance  | 0.3 mm |

Want me to adjust anything? Just say e.g. "make it 5mm taller" or "wider cable slot."
```

Only include parameters the user would plausibly want to change. Skip internal constants like `eps` or `nozzle_d`. Group them logically (dimensions first, then structural, then tolerances).

## Output Checklist

Before delivering a model, verify:
- [ ] All dimensions are parameterized (no magic numbers in geometry code)
- [ ] Wall thickness >= 1.2mm
- [ ] Designed for printability (every region in `overhangs` is a short bridge, removed, or called out as needing support)
- [ ] Print orientation noted in comments
- [ ] STL exported and file size is reasonable (not 0 bytes)
- [ ] Clear parameter names with units
- [ ] Script runs without errors
- [ ] **Multi-view preview generated and visually inspected**
- [ ] **Preview shows correct shape, features, and proportions**
- [ ] **Bounding box dimensions match requirements** (`bboxes` in the wrapper JSON)
- [ ] Every part fits the user's printer (`--bed` passed)
- [ ] Every part is one valid solid (`isValid()`, `solids().size() == 1`)
- [ ] Mating parts checked for collision and capture, and moving ones with `check_motion` (multi-part only)
- [ ] For a holder: every step of its use checked, and no port, vent or button covered
- [ ] Exploded and section sheets inspected (multi-part only)
- [ ] STL, preview PNG and viewer page delivered to user
