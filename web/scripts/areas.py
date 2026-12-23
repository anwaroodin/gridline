"""NESO's DNO licence areas -> web/app/areas.json, one simplified SVG path per area.

Run by hand when NESO publishes new boundaries (stdlib only):
    python web/scripts/areas.py DNO_License_Areas.geojson

Source: https://www.neso.energy/data-portal/gis-boundaries-gb-dno-license-areas, in British
National Grid metres (EPSG:27700), a flat projection already, so x/y map straight onto the SVG.
"""

import json
import sys
from pathlib import Path

TOLERANCE = 1000  # metres; finer adds kB a phone has to download for no visible gain
SCALE = 1000  # metres per SVG unit, so GB fits in about 700 x 1250


def simplify(pts: list, tol: float) -> list:
    """Douglas-Peucker; keeps both ends."""
    keep = {0, len(pts) - 1}
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5 or 1e-9
        far, i = max(
            (
                (abs(dy * x - dx * y + x2 * y1 - y2 * x1) / n, i)
                for i, (x, y) in enumerate(pts[a + 1 : b], a + 1)
            ),
            default=(0, None),
        )
        if far > tol:
            keep.add(i)
            stack += [(a, i), (i, b)]
    return [p for i, p in enumerate(pts) if i in keep]


def ring_path(ring: list, top: float) -> str:
    # a closed ring starts and ends on one point: simplify its two halves
    m = len(ring) // 2
    pts = simplify(ring[: m + 1], TOLERANCE)[:-1] + simplify(ring[m:], TOLERANCE)
    if len(pts) < 4:
        return ""  # an islet smaller than the tolerance
    xy = [f"{x / SCALE:.1f} {(top - y) / SCALE:.1f}" for x, y, *_ in pts[:-1]]
    return "M" + "L".join(xy) + "Z"


fc = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
polys = lambda g: [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
xs, ys = zip(
    *(
        p[:2]
        for f in fc["features"]
        for poly in polys(f["geometry"])
        for r in poly
        for p in r
    )
)
left, top = min(xs), max(ys)
areas = []
for f in sorted(fc["features"], key=lambda f: f["properties"]["Name"]):
    shifted = [
        [[(x - left, y) for x, y, *_ in r] for r in poly]
        for poly in polys(f["geometry"])
    ]
    d = "".join(ring_path(r, top) for poly in shifted for r in poly)
    p = f["properties"]
    areas.append({"code": p["Name"], "name": p["Area"], "dno": p["DNO_Full"], "d": d})
out = {
    # the SVG's origin in BNG metres, so a point (easting, northing) can be placed on it
    "left": round(left),
    "top": round(top),
    "width": round((max(xs) - left) / SCALE),
    "height": round((top - min(ys)) / SCALE),
    "areas": areas,
}
dest = Path(__file__).parents[1] / "app" / "areas.json"
dest.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
print(f"wrote {dest}: {len(areas)} areas, {dest.stat().st_size / 1e3:.0f} kB")
