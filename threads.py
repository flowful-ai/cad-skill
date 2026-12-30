"""Printable screw threads for lids, jars, caps and knobs.

Model both parts where they sit when the lid is closed, then add the thread:

    from threads import Thread
    thread = Thread(major_d=50, pitch=4, starts=2, clearance=0.4)
    neck = cq.Workplane("XY").circle(thread.minor_d / 2).extrude(14)
    lid = cq.Workplane("XY").circle(30).extrude(16)
    lid = lid.cut(cq.Workplane("XY").circle(thread.bore_d / 2).extrude(14))
    neck = thread.external(neck, 0.5, 13)
    lid = thread.internal(lid, 0.5, 13.5)

Both parts take their thread from the same helix around the Z axis, so they
mesh where they were modelled. Turn or move a part only afterwards.

Right-handed, flanks under 45 degrees, so it prints upright without supports.
It fits its own counterpart, not a standard screw or bottle.

Vendored like gridfinity.py: copy it next to the model script.
"""
import math

import cadquery as cq

_FLANK = 0.325  # axial height of a flank, in pitches. Above _DEPTH: under 45 deg
_DEPTH = 0.3    # height of the ridge, in pitches
_FADE = 0.08    # turns over which a ridge rises to its full height
_EMBED = 0.3    # mm the foot is sunk into the wall, for a clean union
_STEPS = 36     # spline points per turn


class ThreadError(ValueError):
    pass


class Thread:
    """One thread and its counterpart. All dimensions in mm.

    major_d    outer diameter of the external thread
    pitch      distance between neighbouring ridges
    starts     number of ridges; one turn moves the lid starts * pitch
    clearance  radial gap, per side (0.3 PLA, 0.4 PETG)
    """

    def __init__(self, major_d, pitch=4.0, starts=1, clearance=0.3):
        if pitch < 2:
            raise ThreadError(
                f"pitch {pitch} mm is too fine to print with a 0.4 mm nozzle; "
                "use at least 2, or a metal insert for a machine screw")
        self.depth = _DEPTH * pitch
        if self.depth - clearance < 0.3:
            raise ThreadError(
                f"ridges {self.depth:.2f} mm high with {clearance} mm clearance "
                "barely overlap; use a larger pitch or a smaller clearance")
        if major_d < 4 * pitch:
            raise ThreadError(f"major_d {major_d} mm is too small for pitch {pitch}")
        self.major_d, self.pitch, self.starts = major_d, pitch, starts
        self.clearance = clearance
        self.lead = starts * pitch                      # travel per turn
        self.minor_d = major_d - 2 * self.depth         # cylinder to put external() on
        self.bore_d = major_d + 2 * clearance           # hole to put internal() in
        self.play = clearance * _FLANK / _DEPTH         # up and down, when closed

    def external(self, body, z0, z1):
        """`body` with ridges from z0 to z1 on its cylinder of minor_d."""
        return self._add(body, self.minor_d / 2, self.major_d / 2, z0, z1, 0)

    def internal(self, body, z0, z1):
        """`body` with ridges from z0 to z1 in its hole of bore_d."""
        return self._add(body, self.bore_d / 2, self.minor_d / 2 + self.clearance,
                         z0, z1, self.pitch / 2)

    def unscrew(self, part, turns):
        """The part with the internal thread, `turns` open from closed."""
        return part.rotate((0, 0, 0), (0, 0, 1), 360 * turns).translate(
            (0, 0, turns * self.lead))

    def _add(self, body, wall_r, tip_r, z0, z1, phase):
        out = 1 if tip_r > wall_r else -1
        slope = _FLANK / _DEPTH
        # Half the flat on the tip: leaves the same gap on the flanks as on the tip.
        crest = (0.5 - _FLANK) / 2 * self.pitch
        foot = crest + slope * (self.depth + _EMBED)    # half the ridge, sunk part included
        lo, hi = z0 + foot, z1 - foot                   # centre of the ridge at its ends
        turns = (hi - lo) / self.lead
        if turns < 0.5:
            raise ThreadError(
                f"{z1 - z0:.1f} mm of length leaves {max(turns, 0):.2f} turns of "
                f"thread; needs {2 * foot + 0.5 * self.lead:.1f} mm or more")
        n = math.ceil(turns * _STEPS) + 1
        for k in range(self.starts):
            # Four helical edges joined by ruled faces.
            curves = [[], [], [], []]
            for i in range(n):
                z = lo + (hi - lo) * i / (n - 1)
                a = 2 * math.pi * ((z - phase) / self.lead + k / self.starts)
                rise = min(1.0, min(z - lo, hi - z) / (_FADE * self.lead))
                # The ends stay a little proud of the wall. A ridge that dives
                # into it leaves a sliver there and the mesh comes out open.
                rise = 0.2 + 0.8 * rise * rise * (3 - 2 * rise)
                foot_r, top_r = wall_r - out * _EMBED, wall_r + out * rise * self.depth
                for curve, r, side in zip(curves, (foot_r, top_r, top_r, foot_r),
                                          (-1, -1, 1, 1)):
                    half = crest + slope * abs(tip_r - r)
                    curve.append(cq.Vector(r * math.cos(a), r * math.sin(a),
                                           z + side * half))
            edges = [cq.Edge.makeSpline(c) for c in curves]
            faces = [cq.Face.makeRuledSurface(edges[j], edges[(j + 1) % 4])
                     for j in range(4)]
            faces += [cq.Face.makeFromWires(cq.Wire.makePolygon(
                [c[end] for c in curves], close=True)) for end in (0, -1)]
            ridge = cq.Solid.makeSolid(cq.Shell.makeShell(faces)).fix()
            body = body.union(cq.Workplane(obj=ridge))
        if not body.val().isValid() or body.solids().size() != 1:
            raise ThreadError(
                "the ridges did not join the part: check that it has a plain "
                f"cylinder of diameter {2 * wall_r:.2f} from z={z0} to z={z1}")
        return body
