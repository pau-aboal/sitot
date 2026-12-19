"""Refresh the offline municipal outlines from https://geo.api.gouv.fr/decoupage-administratif/communes."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen


def simplify(points):
    """Douglas-Peucker for approximate background shapes only, never for travel distances."""
    x, y = points[0]
    dx, dy = points[-1][0] - x, points[-1][1] - y
    length = dx * dx + dy * dy
    best, index = 0.00055 ** 2, None
    for i, (a, b) in enumerate(points[1:-1], 1):
        t = min(1, max(0, ((a - x) * dx + (b - y) * dy) / length)) if length else 0
        dist = (a - x - dx * t) ** 2 + (b - y - dy * t) ** 2
        if dist > best:
            best, index = dist, i
    if index is None:
        return [[round(a, 4), round(b, 4)] for a, b in (points[0], points[-1])]
    return simplify(points[:index + 1])[:-1] + simplify(points[index:])


def load(code):
    url = f"https://geo.api.gouv.fr/departements/{code}/communes?format=geojson&geometry=contour"
    with urlopen(url, timeout=30) as f:
        features = json.load(f)["features"]
    shapes = []
    for feature in features:
        props, geometry = feature["properties"], feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        for polygon in polygons:
            ring = polygon[0]
            if any((1.98 < x < 2.61 and 48.56 < y < 49.10) or (4.65 < x < 5.06 and 45.50 < y < 45.92)
                   for x, y, *_ in ring):
                shapes.append([props["nom"], props.get("population", 0), simplify(ring)])
    return shapes


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        shapes = [s for group in pool.map(load, "75 77 78 91 92 93 94 95 69 01 38".split()) for s in group]
    target = Path(__file__).resolve().parents[1] / "app/geo/communes.json"
    target.write_text(json.dumps(sorted(shapes, key=lambda x: -x[1]), separators=(",", ":"), ensure_ascii=False),
                      encoding="utf8")
    print(len(shapes), target.stat().st_size)
