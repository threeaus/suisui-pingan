#!/usr/bin/env python3
"""名画 → 彩色玻璃数据 的离线流水线。

用法：  python3 tools/build_pics.py [id ...] [--no-inject]
  读 tools/src/<id>.jpg（博物馆/维基共享资源的公共领域扫描，来源见 tools/SOURCES.md）
  写 tools/out/<id>.json、tools/out/<id>_preview.png，并把全部数据注入 index.html 的 PICDATA 标记之间。

步骤：保边平滑(mean-shift) → SLIC 超像素 → 按 Oklab 色差贪心合并成玻璃片 → Oklab k-means 定调色板
      → 结构张量取笔触方向场 → 轮廓矢量化并简化 → 紧凑编码。
"""
import sys, os, json, math, heapq
import numpy as np, cv2
from skimage.segmentation import slic
from sklearn.cluster import KMeans

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WK, UP = 360, 3            # 工作分辨率（宽），以及描轮廓时的放大倍数
NCELL = 760                # 【每幅画的格子数】≈ 拼满需要的碎片数
PICS = [   # 顺序 = 解锁顺序（循序渐进：越往后对比越强、玩法越多）
    dict(id='starry', name='星月夜', by='梵高 · 1889', k=9, pieces=330, crop=(.012, .015, .988, .985), paint=[(.44, .70, .99, .97, 10)]),
    dict(id='redfuji', name='凯风快晴', by='葛饰北斋 · 约 1831', k=8, pieces=320, crop=(.035, .05, .965, .95)),
    dict(id='cafe', name='夜晚露天咖啡座', by='梵高 · 1888', k=9, pieces=340, crop=(.02, .015, .98, .985), paint=[(.05, .45, .95, .98, 13)]),
    dict(id='wave', name='神奈川冲浪里', by='葛饰北斋 · 约 1831', k=8, pieces=300, crop=(.035, .05, .965, .95)),
    dict(id='pearl', name='戴珍珠耳环的少女', by='维米尔 · 约 1665', k=8, pieces=320, crop=(.0, .0, 1, 1), paint=[(.28, .2, .78, .68, 8)]),
    dict(id='sunflowers', name='向日葵', by='梵高 · 1888', k=8, pieces=300, crop=(.02, .015, .98, .985), paint=[(.1, .03, .95, .72, 16)]),
    dict(id='scream', name='呐喊', by='蒙克 · 1893', k=8, pieces=320, crop=(.02, .015, .935, .985), paint=[(.40, .43, .72, .76, 9), (.03, .29, .2, .5, 12)]),
]
ABC = ''.join(chr(c) for c in range(35, 127) if c not in (39, 92))   # 90 个可直接放进 JS 单引号字符串的字符
Q = 4000                                                              # 坐标量化：x、y 都以「画宽 = 4000」为单位


def oklab(rgb):
    c = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    l = .4122214708 * c[..., 0] + .5363325363 * c[..., 1] + .0514459929 * c[..., 2]
    m = .2119034982 * c[..., 0] + .6806995451 * c[..., 1] + .1073969566 * c[..., 2]
    s = .0883024619 * c[..., 0] + .2817188376 * c[..., 1] + .6299787005 * c[..., 2]
    l, m, s = np.cbrt(l), np.cbrt(m), np.cbrt(s)
    return np.stack([.2104542553 * l + .7936177850 * m - .0040720468 * s,
                     1.9779984951 * l - 2.4285922050 * m + .4505937099 * s,
                     .0259040371 * l + .7827717662 * m - .8086757660 * s], -1)


def unoklab(lab):
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    l = (L + .3963377774 * a + .2158037573 * b) ** 3
    m = (L - .1055613458 * a - .0638541728 * b) ** 3
    s = (L - .0894841775 * a - 1.2914855480 * b) ** 3
    c = np.stack([4.0767416621 * l - 3.3077115913 * m + .2309699292 * s,
                  -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
                  -.0041960863 * l - .7034186147 * m + 1.7076147010 * s], -1)
    c = np.clip(c, 0, 1)
    return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)


def merge_regions(seg, lab, target, min_area, max_area):
    """贪心合并相邻超像素：色差小的先并；片越大越不愿意再并，避免一整块天空糊成一片。"""
    n = seg.max() + 1
    area = np.bincount(seg.ravel(), minlength=n).astype(float)
    mean = np.stack([np.bincount(seg.ravel(), lab[..., i].ravel(), n) for i in range(3)], 1) / area[:, None]
    adj = [set() for _ in range(n)]
    for a, b in ((seg[:, :-1], seg[:, 1:]), (seg[:-1], seg[1:])):
        m = a != b
        for x, y in set(zip(a[m].tolist(), b[m].tolist())):
            adj[x].add(y); adj[y].add(x)
    parent, ver, alive = list(range(n)), [0] * n, [True] * n

    def cost(x, y):
        d = float(np.linalg.norm((mean[x] - mean[y]) * (1.6, 1, 1)))    # 明度差更要紧
        big = (area[x] + area[y]) / max_area
        small = min(area[x], area[y]) < min_area
        return d * (.25 if small else 1) * (1 + big * .15)      # 平坦处先并成大片（之后再按玻璃的切法分开）
    heap = [(cost(x, y), x, y, 0, 0) for x in range(n) for y in adj[x] if x < y]
    heapq.heapify(heap)
    count = n
    while heap:
        c, x, y, vx, vy = heapq.heappop(heap)
        if not (alive[x] and alive[y]) or ver[x] != vx or ver[y] != vy:
            continue
        small = min(area[x], area[y]) < min_area
        if count <= target and not small:
            continue
        mean[x] = (mean[x] * area[x] + mean[y] * area[y]) / (area[x] + area[y]); area[x] += area[y]
        alive[y] = False; parent[y] = x; ver[x] += 1; count -= 1
        for z in adj[y]:
            adj[z].discard(y)
            if z != x:
                adj[z].add(x); adj[x].add(z)
        adj[x].discard(y)
        for z in adj[x]:
            heapq.heappush(heap, (cost(x, z), min(x, z), max(x, z), ver[min(x, z)], ver[max(x, z)]))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    root = np.array([find(i) for i in range(n)])
    _, out = np.unique(root[seg], return_inverse=True)
    return out.reshape(seg.shape)


def contours_of(mask_up, eps):
    """对放大后的二值掩码做轻微模糊再描边，得到圆顺的多边形（含洞），坐标仍在放大后的像素系。"""
    ys, xs = np.nonzero(mask_up)
    if len(xs) == 0:
        return []
    pad = 3 * UP
    x0, x1, y0, y1 = max(xs.min() - pad, 0), xs.max() + pad + 1, max(ys.min() - pad, 0), ys.max() + pad + 1
    sub = np.pad(mask_up[y0:y1, x0:x1].astype(np.float32), 2)          # 四周补 0，避免贴边被模糊吃掉
    full = mask_up.shape
    # 画的外边界处不该被模糊内缩：贴着画布边的一侧用 1 填充
    sub = cv2.GaussianBlur(sub, (0, 0), UP * 1.25, borderType=cv2.BORDER_REPLICATE)
    bin_ = (sub > .5).astype(np.uint8)
    cs, _ = cv2.findContours(bin_, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        if cv2.contourArea(c) < 5 * UP * UP:
            continue
        c = cv2.approxPolyDP(c, eps, True).reshape(-1, 2).astype(float)
        if len(c) < 3:
            continue
        c[:, 0] = np.clip(c[:, 0] - 2 + x0, 0, full[1]); c[:, 1] = np.clip(c[:, 1] - 2 + y0, 0, full[0])
        out.append(c)
    return out


def enc(polys, scale):
    """多边形列表 → 字符串：每个坐标 2 个字符（90 进制），多边形之间用空格。"""
    parts = []
    for p in polys:
        s = []
        for x, y in p:
            for v in (int(round(x * scale)), int(round(y * scale))):
                v = max(0, min(8099, v)); s.append(ABC[v // 90] + ABC[v % 90])
        parts.append(''.join(s))
    return ' '.join(parts)


def build(cfg):
    path = os.path.join(HERE, 'src', cfg['id'] + '.jpg')
    bgr = cv2.imread(path)
    if bgr is None:
        raise SystemExit('缺少原图：' + path)
    h0, w0 = bgr.shape[:2]
    cx0, cy0, cx1, cy1 = cfg['crop']                                   # 裁掉画框/纸边
    bgr = bgr[int(cy0 * h0):int(cy1 * h0), int(cx0 * w0):int(cx1 * w0)]
    H = int(round(WK * bgr.shape[0] / bgr.shape[1]))
    small = cv2.resize(bgr, (WK, H), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(HERE, 'out', cfg['id'] + '_ref.png'), cv2.resize(small, (WK * UP, H * UP), interpolation=cv2.INTER_CUBIC))
    flt = cv2.pyrMeanShiftFiltering(small, 7, 17)                      # 抹平笔触、保住边缘
    lab = oklab(cv2.cvtColor(flt, cv2.COLOR_BGR2RGB).astype(np.float64) / 255)

    seg = slic(cv2.cvtColor(flt, cv2.COLOR_BGR2RGB), n_segments=1100, compactness=9, sigma=.7, start_label=0)
    px = WK * H
    seg = merge_regions(seg, lab, int(cfg['pieces'] * .95), min_area=px / 5200, max_area=px / 8)
    # 太大的片按玻璃匠的切法分开：用坐标 k-means 得到紧凑、边界平直的小片，而不是超像素留下的阶梯边
    cut, nxt = px / 110, seg.max() + 1
    for i in range(seg.max() + 1):
        ys, xs = np.nonzero(seg == i)
        if len(xs) > cut * 1.6:
            k = int(math.ceil(len(xs) / cut)); pts = np.stack([xs, ys], 1).astype(np.float32)
            sub = KMeans(k, n_init=1, random_state=i).fit(pts[::7]).predict(pts)
            for j in range(1, k):
                seg[ys[sub == j], xs[sub == j]] = nxt; nxt += 1
    n = seg.max() + 1
    area = np.bincount(seg.ravel(), minlength=n).astype(float)
    mean = np.stack([np.bincount(seg.ravel(), lab[..., i].ravel(), n) for i in range(3)], 1) / area[:, None]

    # 调色板：对玻璃片的平均色做带面积权重的 k-means（Oklab），按明度从暗到亮排序
    FW = np.array([1.0, 2.3, 2.3])                                      # 色相差比明度差更值得单独给一种玻璃
    km = KMeans(cfg['k'], n_init=8, random_state=3).fit(mean * FW, sample_weight=np.sqrt(area))
    order = np.argsort(km.cluster_centers_[:, 0]); rank = np.empty_like(order); rank[order] = np.arange(len(order))
    pidx = rank[km.labels_]
    pal_lab = km.cluster_centers_[order] / FW
    def vivid(L):                                                       # 玻璃被光透过：更艳，亮部更亮、暗部更沉
        l = np.clip(L[..., :1], 0, 1); l = l + .16 * np.sin((l - .5) * math.pi) * .5 + .02
        return np.concatenate([l, L[..., 1:] * (1.45 + .25 * l)], -1)
    to_hex = lambda L: '#%02x%02x%02x' % tuple(int(round(v * 255)) for v in unoklab(vivid(L)))
    pal = [to_hex(c) for c in pal_lab]
    share = [float(area[pidx == i].sum() / px) for i in range(cfg['k'])]

    up = cv2.resize(seg.astype(np.int32), (WK * UP, H * UP), interpolation=cv2.INTER_NEAREST)
    sc = Q / (WK * UP)
    pieces = []
    for i in range(n):
        polys = contours_of(up == i, UP * .75)
        if polys:
            pieces.append((int(pidx[i]), to_hex(mean[i]), polys))
    pup = pidx[up]
    major = [contours_of(pup == i, UP * .8) for i in range(cfg['k'])]

    # 笔触方向：结构张量的主方向垂直于笔触
    g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    bl = lambda a: cv2.GaussianBlur(a, (0, 0), 5)
    ang = (.5 * np.arctan2(2 * bl(gx * gy), bl(gx * gx) - bl(gy * gy)) + math.pi / 2) % math.pi

    # 彩绘层：玻璃匠会用深色釉料在玻璃上画出脸、窗户这类拼不出来的细节。这里取原作里「比周围明显更暗」的笔触。
    paint = []
    for bx0, by0, bx1, by1, thr in cfg.get('paint', []):
        hh, ww = bgr.shape[:2]; cropd = bgr[int(by0 * hh):int(by1 * hh), int(bx0 * ww):int(bx1 * ww)]
        tw = int((bx1 - bx0) * WK * UP); th = int(round(tw * cropd.shape[0] / cropd.shape[1]))
        gd = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(cropd, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), UP * .5)
        dark = ((cv2.GaussianBlur(gd, (0, 0), UP * 5) - gd) > thr).astype(np.uint8)
        dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        cs, _ = cv2.findContours(dark, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        for c in cs:
            if cv2.contourArea(c) < 3.5 * UP * UP:
                continue
            c = cv2.approxPolyDP(c, UP * .4, True).reshape(-1, 2).astype(float)
            if len(c) >= 3:
                c[:, 0] += bx0 * WK * UP; c[:, 1] += by0 * H * UP; paint.append(c)
    ph = H / WK
    gc = int(round(math.sqrt(NCELL / ph))); gr = int(round(gc * ph))
    cells, dirs = [], []
    for j in range(gr):
        for i in range(gc):
            x, y = min(WK - 1, int((i + .5) / gc * WK)), min(H - 1, int((j + .5) / gr * H))
            cells.append('%x' % pidx[seg[y, x]]); dirs.append(chr(97 + int(ang[y, x] / math.pi * 16) % 16))

    # 稀有色：占格子很少、又和整幅画反差最大的颜色（月亮的黄、落款的红）——要靠连击才出现的瓶子
    # 合成色：能由另外两种玻璃色「调」出来的颜色——那些格子要两种颜色各落一片才算完成
    K = cfg['k']; cnt = np.bincount([int(c, 16) for c in cells], minlength=K); tot = len(cells)
    glob = (pal_lab * cnt[:, None]).sum(0) / tot
    cand = sorted([i for i in range(K) if 6 <= cnt[i] <= tot * .075], key=lambda i: -np.linalg.norm(pal_lab[i] - glob))
    rare = [int(i) for i in cand[:1]] or [int(np.argmin(np.where(cnt >= 6, cnt, 10 ** 9)))]
    mix = []
    for m in sorted(range(K), key=lambda i: -cnt[i]):
        if m in rare or not (tot * .04 <= cnt[m] <= tot * .2):
            continue
        best = None
        for a in range(K):
            for b in range(a + 1, K):
                if m in (a, b) or a in rare or b in rare or np.linalg.norm(pal_lab[a] - pal_lab[b]) < .1:
                    continue
                d = float(np.linalg.norm((pal_lab[a] + pal_lab[b]) / 2 - pal_lab[m]))
                if best is None or d < best[0]:
                    best = (d, a, b)
        if best and best[0] < .075:
            mix.append([int(m), int(best[1]), int(best[2])]); break
    data = dict(id=cfg['id'], rare=rare, mix=mix, name=cfg['name'], by=cfg['by'], ph=round(ph, 4), gc=gc, gr=gr, pal=pal,
                cells=''.join(cells), dirs=''.join(dirs),
                pieces=[[c, col, enc(polys, sc)] for c, col, polys in pieces],
                major=[enc(m, sc) for m in major], paint=enc(paint, sc))
    # 预览（和游戏里的画法一致：深色底 → 玻璃片 → 细线 → 粗线）
    pv = np.full((H * UP, WK * UP, 3), (29, 42, 59), np.uint8)
    for c, col, polys in pieces:
        rgb = tuple(int(col[k:k + 2], 16) for k in (5, 3, 1))
        cv2.fillPoly(pv, [p.astype(np.int32) for p in polys], rgb, lineType=cv2.LINE_AA)
    for c, col, polys in pieces:
        cv2.polylines(pv, [p.astype(np.int32) for p in polys], True, (29, 42, 59), 1, cv2.LINE_AA)
    for m in major:
        cv2.polylines(pv, [p.astype(np.int32) for p in m], True, (29, 42, 59), 3, cv2.LINE_AA)
    if paint:
        cv2.fillPoly(pv, [p.astype(np.int32) for p in paint], (29, 42, 59), lineType=cv2.LINE_AA)
    cv2.imwrite(os.path.join(HERE, 'out', cfg['id'] + '_preview.png'), pv)
    json.dump(data, open(os.path.join(HERE, 'out', cfg['id'] + '.json'), 'w'), ensure_ascii=False)
    size = len(json.dumps(data, ensure_ascii=False))
    print(f"{cfg['id']}: {len(pieces)} 片, 调色板 {pal}, 占比 {[round(s, 2) for s in share]}, 格子 {gc}x{gr}={gc * gr}, 稀有 {[(pal[i], int(cnt[i])) for i in rare]}, 合成 {[(pal[m], '=', pal[a], '+', pal[b], int(cnt[m])) for m, a, b in mix]}, 数据 {size / 1024:.1f}KB")
    return data


def inject():
    datas = []
    for cfg in PICS:
        p = os.path.join(HERE, 'out', cfg['id'] + '.json')
        if os.path.exists(p):
            datas.append(json.load(open(p)))
    js = 'const PICDATA = [\n' + ',\n'.join(
        '{' + ','.join(f"{k}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in d.items()) + '}' for d in datas) + '\n];'
    f = os.path.join(ROOT, 'index.html'); s = open(f, encoding='utf-8').read()
    a, b = '/*PICDATA-BEGIN*/', '/*PICDATA-END*/'
    if a not in s:
        raise SystemExit('index.html 里没有 PICDATA 标记')
    s = s[:s.index(a) + len(a)] + '\n' + js + '\n' + s[s.index(b):]
    open(f, 'w', encoding='utf-8').write(s)
    print(f'已注入 {len(datas)} 幅画，index.html 共 {len(s.encode()) / 1024:.0f}KB')


if __name__ == '__main__':
    ids = [a for a in sys.argv[1:] if not a.startswith('-')]
    for cfg in PICS:
        if not ids or cfg['id'] in ids:
            build(cfg)
    if '--no-inject' not in sys.argv:
        inject()
