# Mounts: holders, docks, Multiboard walls

Read this before designing a part that holds a real object or hangs on a wall.

## Holders

For a part that holds a real object, the object is half of the design.

**Model the object, not a box of its size.** Build a stand-in from the photos: main body, corners, anything that sticks out (pads, buttons, nozzle), and every opening (vents, ports, strap holes). Measured dimensions go in one parameter group and guesses in another. Use it in the fit checks and add it to the assembly, so the user recognises their object in the viewer. See `examples/multiboard_fan_mount.py`.

**Go through how it is used**, and turn each step into a check in the script or an answer you can give:

| Step | Question | Check |
|------|----------|-------|
| Put in, take out | Does the widest part pass, also turned around if the user may do that? | `check_motion` |
| Knock | Does it stay in when pushed from the side or the front? | `check_mating` |
| Hard tug | Pulled out quickly, does the holder stay on the wall? Gravity alone does not count. | snap, screw or tape on the holder, `overlap` with the part moved past the snap |
| Grip | Can the hand reach the handle? Cut the front low in the middle and keep the corners. | the assembled preview |
| Plugged in | Are ports, buttons, vents and the strap hole free while it sits there? | the assembled preview |
| Hang it up | Can the holder reach its fasteners, and is there room to slide it on? | `check_motion` |

Hold the object by its measured part. Walls beside a narrower part of it add plastic, not support.

## Multiboard walls

For a part that hangs on a Multiboard, **use the bundled `multiconnect.py`; don't model the slots by hand**. Copy it next to the script:

```python
from multiconnect import ABOVE, BACK_T, connectors, cut_slots, slot_positions

xs = slot_positions(width)          # slots 25mm apart, centred
z = back_h - 3 - ABOVE              # height of the connectors
part = cut_slots(part, xs, z)       # last; back flat on Y=0, part at Y-, centred on X=0
```

- Make the back `BACK_T` (6.5mm) thick and at least 28mm high: 10mm below the connectors, 16mm above. Print it upright, without supports.
- The slots click. For `check_motion`, cut the same part with `snap=False`: the connector squeezes past the snap on purpose.
- `connectors(xs, z)` returns stand-ins for the checks and the viewer. Tell the user to get one connector per slot; they are not part of the print.
- Ask which connector the user has. Multipoint and plain snaps need another back.
