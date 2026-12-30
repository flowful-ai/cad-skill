# Design Review & Iteration Guide

## Table of Contents
1. Preview-Analyze-Iterate Workflow
2. Visual Inspection Checklist
3. Dimensional Verification
4. Printability Analysis
5. Common Issues and Fixes

---

## 1. Preview-Analyze-Iterate Workflow

After generating a model, ALWAYS run the preview-analyze-iterate loop before delivering the final STL.

### Step 1: Generate Preview

```bash
# Install dependencies (first time only)
pip install trimesh vtk Pillow

# Generate multi-view preview
python3 preview.py model.stl preview.png --views multi
```

### Step 2: View the Preview

Read the generated PNG file to inspect it visually. The multi-view layout shows the model from 6 angles (isometric, front, right, back-isometric, top, bottom) with dimensions in the footer.

### Step 3: Analyze the Preview

Check against this visual inspection list:

**Shape & Proportions**
- Does the overall shape match what was requested?
- Are proportions reasonable (not too thin, not too bulky)?
- Are all requested features visible (holes, slots, cutouts)?

**Printability**
- Is there a flat bottom surface for bed adhesion?
- Are there visible overhangs > 45 degrees that need supports?
- Do thin features look thick enough to print (> 1.2mm)?
- Are screw bosses and standoffs properly connected to walls?

**Geometry Issues**
- Are there any obviously missing features?
- Do boolean operations look clean (no floating geometry)?
- Are fillets and chamfers applied to the right edges?
- Does the interior look correctly hollowed out?

**Dimensions**
- Check bounding box in the preview footer
- Compare against user's stated requirements
- Verify critical dimensions from the code match visual

### Step 4: Fix Issues

If problems are found:
1. Identify the specific issue from the preview
2. Trace it to the relevant code section
3. Fix the code
4. Re-export STL
5. Re-generate preview
6. Verify the fix

### Step 5: Deliver

Once the preview passes inspection:
1. Export final STL (and optionally STEP)
2. Generate final preview image
3. Share both the STL and preview with the user
4. Note any print recommendations (orientation, supports, infill)

---

## 2. Visual Inspection Checklist

Use this as a structured review after viewing the preview:

```
VISUAL REVIEW
=============
[ ] Overall shape matches request
[ ] All features present (holes, cutouts, mounts, etc.)
[ ] Proportions look correct
[ ] No floating or disconnected geometry
[ ] Flat bottom for printing
[ ] No extreme overhangs visible
[ ] Fillets/chamfers applied correctly
[ ] Wall thickness appears sufficient
[ ] Interior properly hollowed (if applicable)
[ ] Dimensions match requirements (check footer)
```

---

## 3. Dimensional Verification

Beyond visual inspection, verify dimensions programmatically:

```python
import cadquery as cq

# After building the model:
bb = result.val().BoundingBox()
print(f"Width  (X): {bb.xlen:.1f} mm")
print(f"Depth  (Y): {bb.ylen:.1f} mm") 
print(f"Height (Z): {bb.zlen:.1f} mm")
print(f"Volume: {result.val().Volume():.0f} mm³")

# Check specific dimensions
assert abs(bb.xlen - expected_width) < 0.1, f"Width mismatch: {bb.xlen} vs {expected_width}"
```

### Key Checks
- Bounding box matches expected outer dimensions
- Volume is reasonable (not suspiciously small or large)
- Volume > 0 confirms the model is a valid solid
- Compare volume with/without shell to verify wall thickness

### Mating Parts

For lids, joints, segments or anything that fits into another printed part, check the fit in the script with `mating.check_mating`: build both parts, move one to its assembled position, and it asserts they don't intersect there, then that a shift of the clearance plus 0.1mm along each listed axis does intersect, which proves the joint actually locates. For lids that tilt in, threads and hinges, run `mating.check_motion` as well. See "Multi-Part Models" in `SKILL.md`.

### Assemblies

When the script calls `export_assembly`, view both sheets after `--preview`.

`*_exploded_preview.png`:
- Is every part there, on the right side and the right way up?
- Can each part travel along its explode direction, or does something block it during assembly?

`*_sections_preview.png` shows cut material in the full color of its part, and what lies behind it in a pale one:
- **Red** means two parts overlap: fix the dimensions, or cut the screw out of the wall it is driven into. The line under the panels says whether there is any, and how small an overlap these images can miss. Only `check_mating` rules out the smaller ones.
- Is there a visible gap where a clearance was planned? At 100mm across, 0.3mm is about 2 pixels. Measure smaller ones in the viewer page.
- Are walls, floors and screw bosses as thick as intended, all the way round?
- Do screws reach their boss, with room below the tip?
- Does the lid rest on the surface it should rest on?

If a joint is in none of the panels, add a plane through it to `sections`.

### Watertight Check

Non-watertight meshes are the most common cause of slicing failures. Always verify:

```python
from mesh_io import load_mesh  # run from the skill's directory

tm = load_mesh("model.stl")
if tm.is_watertight:
    print("Mesh is watertight (good)")
else:
    print("WARNING: Mesh is NOT watertight — will cause slicing issues")
    # Common causes: unclosed shells, boolean artifacts, zero-thickness faces
```

`preview.py` and `run_cadquery_model.py` do this check for you. Like slicers, `load_mesh` ignores the zero-area triangles that CadQuery leaves at some corners. Plain `trimesh.load` keeps them and can call the same good file open.

---

## 4. Printability Analysis

### Overhang Detection

`run_cadquery_model.py` reports `overhangs` for every STL when run with `--preview`, `--strict` or `--bed`. It measures the surfaces that lean more than 45 degrees from vertical, leaving out the faces resting on the bed:

```json
"overhangs": [{"stl": "table.stl", "area_mm2": 3500.0,
               "regions": [{"area_mm2": 3500.0, "min": [-30, -30, 20], "max": [30, 30, 20]}]}]
```

The part is measured as exported, with its lowest point on the bed, so export it in the print orientation. Each region has its bounding box in model coordinates, to trace it back to the feature that made it. Only the five largest are listed; `area_mm2` adds up all of them. Regions under 1mm² are ignored.

**A region as large as the floor, at z=0**: the part does not stand on its floor. Something reaches below it, often a gusset or a chamfer by 0.1mm. Fix that first, the rest of the list is wrong until then.

An overhang never fails the run, because some are fine. Decide for each region:
- **Bridge**: a flat ceiling held on two opposite sides, less than 20mm between them, prints without support. The list does not say what holds a region, so look at the preview: held on one side only, it starts in mid-air. The gaps between Gridfinity feet show up this way.
- **Small round hole through a wall** (up to about 8mm across): the curved top holds itself. For larger ones use a teardrop.
- **Anything else**: rotate the part, or replace the ceiling with a 45 degree chamfer. If neither works, recommend supports at delivery.

### Thin Wall Detection

```python
def estimate_min_wall(result):
    """Rough check - compare shelled vs non-shelled volume."""
    vol = result.val().Volume()
    bb = result.val().BoundingBox()
    outer_vol = bb.xlen * bb.ylen * bb.zlen
    fill_ratio = vol / outer_vol
    
    if fill_ratio < 0.15:
        print("⚠ Very thin walls - may be fragile")
    elif fill_ratio < 0.3:
        print("✓ Thin-walled design (typical for enclosures)")
    else:
        print("✓ Solid/thick-walled design")
    
    return fill_ratio
```

---

## 5. Common Issues and Fixes

### Issue: Feature not visible in preview
**Cause**: Boolean operation failed silently
**Fix**: Check that cutting bodies actually overlap the main body. Print intermediate volumes.

### Issue: Model looks correct but walls are paper-thin
**Cause**: Shell thickness too small, or shell removed wrong faces
**Fix**: Verify shell direction (negative = inward) and thickness >= 1.2mm

### Issue: Standoffs appear disconnected
**Cause**: Union failed because standoffs don't touch the body
**Fix**: Ensure standoff base cylinder intersects with the floor/wall of the body

### Issue: Cutout in wrong position
**Cause**: Coordinate system confusion - CadQuery centers at origin by default
**Fix**: Use `centered=(True, True, False)` and verify offsets from known reference points

### Issue: Fillets look wrong or preview crashes
**Cause**: Fillet radius too large for the edge
**Fix**: Reduce fillet radius. Rule of thumb: fillet radius < half the smallest adjacent face dimension

### Issue: Preview shows correct shape but dimensions are wrong
**Cause**: Forgot to update a parameter or used wrong variable
**Fix**: Add assertions comparing bounding box to expected dimensions
