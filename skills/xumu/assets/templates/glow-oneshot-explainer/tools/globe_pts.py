# 重新生成 data/land.json：Natural Earth 陆地（world-atlas 的 land-110m.json，公有领域）→ 均匀铺开的陆地光点 [[lon, lat], ...]。
# 模板已经带了一份生成好的 data/land.json（来自《人类发展史》，间距 1.6°），一般不用重跑。
#   npm install world-atlas      （拿到 node_modules/world-atlas/land-110m.json）
#   python tools/globe_pts.py node_modules/world-atlas/land-110m.json data/land.json
# 依赖 numpy、pillow。改 STEP 可以调疏密（越小越密、越慢）。
import json, sys, math
import numpy as np
from PIL import Image, ImageDraw

STEP = 1.6
topo = json.load(open(sys.argv[1], encoding='utf-8'))
sc, tr = topo['transform']['scale'], topo['transform']['translate']
arcs = []
for a in topo['arcs']:
    x = y = 0; pts = []
    for dx, dy in a:
        x += dx; y += dy; pts.append((x * sc[0] + tr[0], y * sc[1] + tr[1]))
    arcs.append(pts)
def ring(ids):
    out = []
    for i in ids:
        p = arcs[i] if i >= 0 else arcs[~i][::-1]; out.extend(p[1:] if out else p)
    return out
K = 10
im = Image.new('L', (360 * K, 180 * K), 0); d = ImageDraw.Draw(im)
for obj in topo['objects'].values():
    for g in obj.get('geometries', [obj]):
        for poly in (g['arcs'] if g['type'] == 'MultiPolygon' else [g['arcs']]):
            for k, r in enumerate(poly):
                d.polygon([((lo + 180) * K, (90 - la) * K) for lo, la in ring(r)], fill=255 if k == 0 else 0)
land = np.array(im) > 127
pts = []
lat = -58.0
while lat <= 80:
    dlon = STEP / max(.2, math.cos(math.radians(lat)))
    lon = -180.0 + (hash(round(lat, 1)) % 7) * .1
    while lon < 180:
        if land[int((90 - lat) * K), int((lon + 180) * K) % (360 * K)]: pts.append([round(lon, 2), round(lat, 2)])
        lon += dlon
    lat += STEP
json.dump(pts, open(sys.argv[2], 'w'))
print('land dots', len(pts))
