"""Background art for the slide deck: our 22x22 city drawn in the dashboard's dark palette.
Run from the repository root:  python report/make_deck_art.py  ->  report/deck/city.png"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from delivery.instance import load_city  # noqa: E402

CELL, GAP = 100, 6
# grid codes: -1 blocked, 0 road, 1 grass, 2 mud, 3 ford
COLOUR = {-1: (11, 12, 14), 0: (46, 50, 58), 1: (34, 48, 30), 2: (52, 42, 36), 3: (24, 42, 62)}

city = load_city({})
n = city.n if hasattr(city, "n") and isinstance(city.n, int) else city.grid.shape[0]
size = n * CELL
img = Image.new("RGB", (size, size), (11, 12, 14))
d = ImageDraw.Draw(img)
for r in range(n):
    for c in range(n):
        x, y = c * CELL, r * CELL
        d.rounded_rectangle([x + GAP, y + GAP, x + CELL - GAP, y + CELL - GAP], radius=14,
                            fill=COLOUR[int(city.grid[r, c])])
# tunnels as dashed lime lines, stops as lime rings, depot as a solid square
lime = (212, 255, 58)
for a, b in city.tunnels:
    (r1, c1), (r2, c2) = a, b
    p1 = (c1 * CELL + CELL // 2, r1 * CELL + CELL // 2)
    p2 = (c2 * CELL + CELL // 2, r2 * CELL + CELL // 2)
    steps = 40
    for i in range(0, steps, 2):
        t0, t1 = i / steps, (i + 1) / steps
        d.line([(p1[0] + (p2[0] - p1[0]) * t0, p1[1] + (p2[1] - p1[1]) * t0),
                (p1[0] + (p2[0] - p1[0]) * t1, p1[1] + (p2[1] - p1[1]) * t1)], fill=(110, 130, 40), width=8)
for (r, c) in city.stops:
    cx, cy = c * CELL + CELL // 2, r * CELL + CELL // 2
    d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], outline=lime, width=10)
r, c = city.start
d.rounded_rectangle([c * CELL + 18, r * CELL + 18, c * CELL + CELL - 18, r * CELL + CELL - 18], radius=10, fill=lime)
out = ROOT / "report" / "deck"
out.mkdir(parents=True, exist_ok=True)
img.save(out / "city.png", optimize=True)
print("wrote", out / "city.png", img.size)
