# Joints: snap-fits, screw threads, print-in-place hinges

Read this before designing a part that clips, screws or turns. The numbers are starting points for a 0.4mm nozzle. For a joint that has to work the first time, offer a test piece: just the joint, cut out of the model.

Clearances here are **per side**. A 10mm pin in a 10.6mm hole has 0.3mm clearance.

| Joint | Clearance per side |
|-------|--------------------|
| Snap lid, lip to wall | 0.15-0.2mm |
| Parts that slide or lift off | 0.3mm |
| Screw thread, radial | 0.3mm PLA, 0.4mm PETG |
| Print-in-place hinge | 0.3mm between cones, 0.4mm between flat faces |

## Snap-fits

**Bend along the layers.** An upright hook bends across its layers and breaks there. Make the bending part a strip that lies flat in the print, and let a short, stiff lip on it carry the ridge. For a lid, a slot parallel to the edge frees such a strip, held at both ends. See `examples/snap_lid_box.py`.

**Calculate the strain** and assert it in the script. `t` is the thickness in the direction it bends, `L` the free length, `y` how far it bends (ridge height minus the gap):

| Bending part | Strain at the root |
|--------------|--------------------|
| Held at one end | `1.5 * t * y / L**2` |
| Held at both ends, stiff lip of width `w` in the middle | `3 * t * y / a**2`, with `a = (L - w) / 2` |

Keep it under 1% in PLA and 2% in PETG for something opened again and again, and half that if it has to bend across the layers. Too high: make the strip longer or the lip narrower first, then make it thinner. The lip does not bend, so only the legs `a` on each side of it count: a wide lip can triple the strain. If the lip is off-centre, use the shorter leg.

- Ridge 0.5-0.8mm high. Slope it 45 degrees on both sides if it has to reopen, and give the user a place to pull. For a latch that has to hold in a bag, make the holding side flatter (30 degrees from flat) and add a tab that pulls it open. A flat back holds for good.
- Leave room behind the strip for the full bend, plus 0.3mm.
- On a 45 degree ridge, the gap at the side becomes the same play up and down.

## Screw threads

Use the bundled `threads.py` (copy it next to the script). Do not build threads from `twistExtrude`: the shape looks fine, but fit checks on it can run for minutes.

```python
from threads import Thread

thread = Thread(major_d=50, pitch=4, starts=2, clearance=0.4)
# Both parts in the closed position, around the Z axis:
neck = thread.external(neck, z0, z1)   # on a plain cylinder of thread.minor_d
lid = thread.internal(lid, z0, z1)     # in a plain hole of thread.bore_d

check_mating(neck, lid, clearance=thread.clearance, axes=("x",))
check_motion(neck, lid, thread.unscrew, (0.25, 0.6))
```

- Work out the height from the turns: `turns * thread.lead + 1.5 * pitch`. The tapered ends release the lid 0.1-0.25 turns early. A neck that is too short comes off in half a turn.
- Two starts and a 4mm pitch suit jars and lids. One start holds tighter and takes longer to open.
- Make the plain cylinder, bore, chamfers and fillets first, and add the thread last. Do all other cuts before it.
- Each check on a thread takes several seconds, so use one axis and two or three steps.
- Leave 0.3-0.5mm between skirt and shoulder, so that the lid closes on the rim. When the contents need the full bore, close on the shoulder instead and leave the gap at the rim.
- For standard machine screws, use heat-set inserts or nuts instead of printed threads.

See `examples/screw_jar.py`.

## Print-in-place hinges

- **Cones, not a pin.** Give the outer knuckles 45 degree cones that reach into 45 degree sockets in the middle one. A straight pin prints as a bridge inside its hole and fuses to it. Cones about 1.7mm deep hold the lid in every direction.
- Print it open and flat, with the axis parallel to the bed. Carry each knuckle on a 45 degree gusset from its wall, and check that the gusset ends above the bed.
- Put the axis 0.1mm above the rims, so that they stay 0.2mm apart when shut. Otherwise they touch at the back before the latch closes.
- Measure the gap in the **printed** position, over the whole part: `assert body.val().distance(lid.val()) > 0.28`. `check_mating` looks at the closed position and cannot see parts that fuse on the bed.
- Swing it: `check_motion(body, lid, turn, steps=range(0, 181, 10))`.
- Export both halves as one STL with `cq.Compound.makeCompound([body.val(), lid.val()])`. For the assembly, rotate the lid shut.
- Tell the user to work the hinge loose gently after printing.
