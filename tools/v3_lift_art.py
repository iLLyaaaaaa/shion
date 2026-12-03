r"""3.7 S1：拎起用的手脚变体（举手 / 垂手 / 缩腿）。

.venv\Scripts\python -m tools.v3_lift_art build [--out build/v37-s1]

1. Gemini 图缩到 rig 画布，用没改动的部分拟合“等比 + 平移”（缩腿图整个人上移了约 6 像素，不能只看边界）。
2. 每个变体在一个多边形里取：贴白底的一侧用去白底轮廓；压在头发 / 裙子上的一侧用与“去臂”图的差异；
   肩根整块取（深色袖子和深色衣身之间没有差异）。
3. 去掉原手臂以后衣身侧面有破碎边，只在“原手臂遮罩膨胀后的区域 Z”里用举手图补，Z 外逐像素不变。
4. 切片写 assets/sprites/v3/lift/，rig.json 只按字节在末尾插一段 ``lift_variants``（不进 ``parts``）。
只读 raw。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.optimize import least_squares

from tools.v3_replace_expressions import warp_affine
from v3proto.render import DEFAULT_RIG, Rig

RAW = Path("assets/sprites/raw/v3")
REFERENCE = RAW / "v3.1/ref_no_pink.png"
SOURCES = {"up": RAW / "v3.7/lift-arms-up_gemini.png",
           "limp": RAW / "v3.7/lift-arms-limp_gemini.png",
           "tucked": RAW / "v3.7/lift-legs-tucked_gemini.png"}
OUT = Path("build/v37-s1")
FOLDER = "lift"
KEY = "lift_variants"
# 拟合用的框（rig 坐标）：都避开各自变化的区域
FIT = {"up": ((300, 420, 760, 560), (470, 720, 650, 1000), (320, 960, 770, 1060), (340, 1120, 720, 1400)),
       "limp": ((300, 420, 760, 600), (480, 720, 640, 1000), (340, 1120, 720, 1400)),
       "tucked": ((470, 700, 640, 1000), (440, 920, 740, 1045))}
OUTLINE_DARK = 35      # 深色描边的最小通道，去白底时按它换算透明度
OPEN = 5               # 去掉粘在轮廓上的头发描边短桩
OUTLINE_RED = 28       # 描边是暗红（R 明显大于 B），布料是紫灰
OUTLINE_WIDTH = 11     # 描边宽度上限
DARK = 125             # 最大通道低于它算描边或深色布料
Z_GROW = 5             # 衣身修补区 = 原手臂遮罩膨胀
Z_FEATHER = 1.5

# 外多边形：切片不会超出它；core：里面一律取
SHAPES = {
 "arm_l_up": {
  "outer": ((154, 640), (156, 610), (172, 582), (196, 562), (222, 562), (236, 570), (246, 557), (268, 557), (277, 572),
            (281, 600), (298, 612), (352, 650), (398, 677), (424, 693), (446, 706), (470, 732), (476, 765), (464, 797), (440, 811),
            (412, 816), (392, 809), (372, 803), (330, 780), (296, 762), (262, 746), (228, 722), (226, 700), (234, 686),
            (205, 682), (176, 688), (160, 668)),
  "core": ((300, 640), (345, 668), (400, 690), (432, 704), (462, 735), (468, 765), (456, 792), (430, 803), (400, 805),
           (370, 788), (310, 755), (262, 730))},
 "arm_r_up": {
  "outer": ((794, 625), (796, 590), (806, 573), (824, 572), (832, 584), (850, 577), (872, 580), (880, 592), (896, 598),
            (902, 616), (914, 626), (912, 648), (914, 668), (900, 684), (872, 690), (864, 692), (860, 722), (846, 738),
            (800, 766), (740, 792), (706, 820), (686, 827), (678, 800), (668, 768), (666, 744), (672, 712), (690, 696),
            (740, 662)),
  "core": ((786, 645), (735, 678), (694, 706), (676, 720), (672, 746), (676, 768), (688, 800), (694, 812), (720, 792),
           (790, 758), (840, 728), (815, 690))},
 "arm_l_limp": {
  "outer": ((400, 742), (408, 722), (428, 716), (448, 722), (464, 742), (468, 772), (470, 800), (463, 838), (460, 852),
            (449, 884), (432, 918), (412, 958), (400, 992), (392, 1009), (366, 1010), (362, 1040), (354, 1062),
            (330, 1064), (306, 1074), (275, 1084), (244, 1078), (236, 1045), (250, 1000), (266, 978), (268, 900),
            (310, 845), (350, 805)),
  "core": ((412, 740), (430, 726), (448, 730), (459, 748), (462, 775), (464, 800), (456, 838), (440, 880), (424, 914),
           (404, 955), (388, 998), (360, 990), (290, 955), (300, 910), (340, 860), (380, 800))},
 "arm_r_limp": {
  "outer": ((668, 742), (678, 724), (690, 722), (704, 745), (730, 800), (760, 845), (800, 890), (822, 950), (814, 975),
            (842, 1040), (846, 1062), (830, 1078), (800, 1088), (770, 1074), (752, 1050), (752, 1022), (768, 1000),
            (750, 984), (730, 946), (704, 908), (690, 880), (676, 840), (664, 800), (662, 768)),
  "core": ((676, 745), (686, 734), (700, 760), (725, 810), (760, 862), (784, 900), (800, 950), (792, 985), (826, 1050), (802, 1068), (774, 1048), (764, 1016), (772, 996), (756, 978),
           (736, 940), (710, 902), (696, 872), (682, 835), (671, 800), (669, 770))},
}
# 缩腿（已对齐的坐标）：裙边以下
LEG_SPLIT = ((562, 1040), (566, 1078), (571, 1110), (574, 1148), (574, 1440))  # 两腿分界（中间那条描边两边都留）
LEG_LINE_HALF = 7
LEG_TOP = 1036
# 裙子下沿（对齐后的缩腿图，含描边）：这条线以上不是腿
HEM = ((300, 1042), (355, 1048), (410, 1072), (418, 1037), (470, 1050), (520, 1062), (566, 1065), (600, 1066),
       (640, 1066), (655, 1060), (690, 1060), (700, 1066), (760, 1048))
LEG_BOX = (290, 1030, 790, 1440)
LUMP = ((340, 792), (372, 800), (400, 812), (407, 822), (408, 868), (408, 882), (340, 876))  # 举手图左腰多画的一块
FORCE = (((690, 818), (728, 800), (728, 850), (702, 846)),   # 右腋下：body_under 多出的尖角
         ((655, 770), (672, 770), (680, 815), (655, 815)))   # 右边纽扣：原来被手臂切掉一半
# 站姿裙边（含描边）：线以下是腿；踢腿时裙子里不能留腿的碎片
STAND_HEM = ((404, 1066), (409, 1040), (415, 1037), (470, 1053), (520, 1064), (566, 1067), (690, 1067), (722, 1060))
LEG_CUT = 1074         # 踢腿用的腿：这一行以上重铺到 LEG_TOP，藏在裙子里（皮肤铺成裙下的粉色阴影）


def polygon(points, shape):
    image = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(image).polygon([tuple(p) for p in points], fill=255)
    return np.asarray(image) > 0


def part_canvas(rig, name, image=None):
    p = rig.parts[name]
    out = np.zeros((rig.size[1], rig.size[0], 4), np.uint8)
    a = np.asarray(image if image is not None else rig.images[name])
    out[p["y"]:p["y"] + a.shape[0], p["x"]:p["x"] + a.shape[1]] = a
    return out


def load(path, size=None):
    with Image.open(path) as im:
        im = im.convert("RGB")
        if size is not None and im.size != size:
            im = im.resize(size, Image.Resampling.LANCZOS)
        return np.asarray(im)


def fit_similarity(reference, source, boxes):
    """warp_affine 参数，只允许等比缩放和平移。"""
    yy, xx = np.indices(reference.shape[:2])
    pick = np.zeros(reference.shape[:2], bool)
    for x0, y0, x1, y1 in boxes:
        pick[y0:y1, x0:x1] = True
    pick &= (xx % 4 == 0) & (yy % 4 == 0)
    x, y = xx[pick].astype(float), yy[pick].astype(float)
    cx, cy = 540.0, 850.0
    p = np.array([1.0, 0.0, 0.0])
    for sigma in (5, 2, 1):
        src = nd.gaussian_filter(source.astype(np.float32), (sigma, sigma, 0))
        ref = nd.gaussian_filter(reference.astype(np.float32), (sigma, sigma, 0))[pick]

        def residual(a):
            sx, sy = a[0] * (x - cx) + cx + a[1], a[0] * (y - cy) + cy + a[2]
            v = np.stack([nd.map_coordinates(src[..., c], [sy, sx], order=1, mode="nearest") for c in range(3)], -1)
            return (v - ref).ravel().astype(float)

        # 步长要够大：图上 0.0002 的尺度变化不到 0.1 像素
        p = least_squares(residual, p, diff_step=(1e-4, 1e-2, 1e-2), x_scale=(.01, 1., 1.), loss="soft_l1",
                          f_scale=20, bounds=([.97, -14, -14], [1.03, 14, 14]), max_nfev=80).x
    s, tx, ty = p
    return np.array([s, 0., cx - s * cx + tx, 0., s, cy - s * cy + ty])  # warp_affine 的参数


def offset(reference, aligned, box, reach=6):
    x0, y0, x1, y1 = box
    t = nd.gaussian_filter(reference[y0:y1, x0:x1].mean(-1), 1)
    t = t - t.mean()
    img = nd.gaussian_filter(aligned.mean(-1), 1)
    best = None
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            v = img[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
            v = v - v.mean()
            score = float((t * v).sum() / np.sqrt((t * t).sum() * (v * v).sum()))
            if best is None or score > best[0]:
                best = (score, dx, dy)
    return [round(best[0], 4), best[1], best[2]]


def background(rgb):
    white = rgb.min(-1) >= 236
    labels, _ = nd.label(white)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    return np.isin(labels, edge[edge > 0])


def cutout(rgb):
    """去白底，贴背景 3 像素内按与描边色的混合比还原颜色和透明度（不留白边）。返回 float RGBA。"""
    bg = background(rgb)
    ring = nd.binary_dilation(bg, iterations=3) & ~bg
    alpha = np.where(bg, 0.0, 1.0)
    m = rgb.min(-1).astype(float)
    alpha[ring] = np.clip((255 - m[ring]) / (255 - OUTLINE_DARK), 0, 1)
    out = rgb.astype(float)
    a = np.maximum(alpha, 1e-3)[..., None]
    out = np.where((ring & (alpha > .03))[..., None], np.clip((out - 255 * (1 - a)) / a, 0, 255), out)
    return np.dstack([out, alpha * 255]), bg


def color_match(source, reference, ring):
    """环上按通道对齐均值（限幅的标准差比），返回校色函数和统计。"""
    src, ref = source[ring].astype(float), reference[ring].astype(float)
    gain = np.clip(ref.std(0) / np.maximum(src.std(0), 1e-6), .95, 1.05)
    shift = ref.mean(0) - src.mean(0) * gain
    info = {"pixels": int(ring.sum()), "gain": [round(float(v), 4) for v in gain],
            "offset": [round(float(v), 2) for v in shift],
            "mean_diff_before": round(float(np.abs(src.mean(0) - ref.mean(0)).max()), 2),
            "mean_diff_after": round(float(np.abs((src * gain + shift).mean(0) - ref.mean(0)).max()), 2)}
    return (lambda a: np.clip(a.astype(float) * gain + shift, 0, 255)), info


def keep_largest(mask):
    labels, count = nd.label(mask, np.ones((3, 3)))
    if not count:
        return mask
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return labels == sizes.argmax()


def rgba(rgb, alpha):
    out = np.dstack([np.clip(np.rint(rgb), 0, 255), np.clip(np.rint(alpha), 0, 255)]).astype(np.uint8)
    out[out[..., 3] < 6] = 0
    return out


def trim_stubs(rgb, mask, bg):
    """举手的手压在头发上，头发的描边会连在手的描边外面：只留离填色（皮肤、白条、布料）不远的描边。"""
    c = rgb.astype(int)
    outline = (c[..., 0] - c[..., 2] >= OUTLINE_RED) & (c.max(-1) < 170) | (c.max(-1) < 60)
    fill = nd.binary_opening(mask & ~outline, iterations=2)
    labels, _ = nd.label(fill)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    fill = np.isin(labels, np.flatnonzero(sizes >= 150))
    # 贴白底的描边外沿还有一圈更深的，放宽几像素，免得切出黑点
    reach = np.where(nd.distance_transform_edt(~bg) <= 5, OUTLINE_WIDTH + 4, OUTLINE_WIDTH)
    kept = mask & (nd.distance_transform_edt(~fill) <= reach)
    yy, xx = np.ogrid[-4:5, -4:5]
    kept = nd.binary_opening(kept, xx * xx + yy * yy <= 18) | nd.binary_dilation(fill, iterations=2) & mask
    return nd.binary_fill_holes(keep_largest(kept)) & mask


def arm_slice(name, aligned, cut, bg):
    """外多边形里，从边界出发、穿过非描边像素能走到的都是底下的头发 / 裙子；剩下的就是袖子和手。"""
    shape = aligned.shape[:2]
    outer, core = polygon(SHAPES[name]["outer"], shape), polygon(SHAPES[name]["core"], shape) if SHAPES[name]["core"] else 0
    dark = aligned.astype(int).max(-1) < DARK
    free = outer & ~dark & ~core
    rim = outer & ~nd.binary_erosion(outer, iterations=2)
    labels, _ = nd.label(free)
    seeds = np.unique(labels[(rim | nd.binary_dilation(bg, iterations=1)) & free])
    outside = np.isin(labels, seeds[seeds > 0])
    mask = outer & ~outside & ~bg
    mask = nd.binary_opening(mask, iterations=OPEN) | (core & outer)
    mask = nd.binary_fill_holes(keep_largest(mask)) & ~bg
    if name.endswith("_up"):
        mask = trim_stubs(aligned, mask, bg)
    soft = np.clip(nd.gaussian_filter(mask.astype(float), .9) * 1.5 - .25, 0, 1)
    near_bg = nd.binary_dilation(bg, iterations=3)
    weight = np.where(near_bg & nd.binary_dilation(mask, iterations=1), 1.0, soft)
    weight[~nd.binary_dilation(mask, iterations=2) | ~nd.binary_dilation(outer, iterations=1)] = 0
    return mask, weight * cut[..., 3]


def body_patch(rig, aligned_up, cut_up, bg_up, arms):
    """去臂衣身：body 和 body_under 的合成，Z 里换成举手图的衣身。返回 (body_lift, body_under_lift, Z, 统计)。"""
    shape = aligned_up.shape[:2]
    zone = nd.binary_dilation(arms, iterations=Z_GROW)
    up_arms = polygon(SHAPES["arm_l_up"]["outer"], shape) | polygon(SHAPES["arm_r_up"]["outer"], shape)
    under = part_canvas(rig, "body_under")
    body = part_canvas(rig, "body")
    merged = Image.fromarray(under)
    merged.alpha_composite(Image.fromarray(body))
    merged = np.asarray(merged).astype(float)
    solid = (merged[..., 3] > 250)
    ring = nd.binary_dilation(zone, iterations=14) & ~nd.binary_dilation(zone, iterations=4) & solid & ~bg_up
    ring &= ~up_arms
    matched, info = color_match(aligned_up, merged[..., :3], ring)
    gemini = np.dstack([matched(cut_up[..., :3]), cut_up[..., 3]])
    gemini[polygon(LUMP, shape)] = 0
    weight = nd.gaussian_filter(zone.astype(float), Z_FEATHER)
    weight[nd.binary_erosion(zone, iterations=2)] = 1
    weight[~nd.binary_dilation(zone, iterations=3)] = 0
    weight[weight < .02] = 0
    # 举手图里被新袖子盖住的地方没有衣身可取：保留现有 body_under 的衣身（那里始终被新袖子盖住）
    hidden = nd.gaussian_filter(nd.binary_dilation(up_arms, iterations=8).astype(float), 1.0)
    weight *= 1 - np.clip(hidden, 0, 1)
    # 头部以外、衣身附近才可能是衣身：排除 Z 里属于头发的 Gemini 像素
    hair = np.zeros(shape, bool)
    for n in ("side_hair_l", "side_hair_r", "ribbon", "head_skin", "bangs"):
        hair |= part_canvas(rig, n)[..., 3] > 0
    weight[hair] = 0
    for points in FORCE:
        weight[polygon(points, shape)] = 1
        zone |= polygon(points, shape)
    w = weight[..., None]
    # 预乘混合，透明处不带黑边
    pa, ga = merged[..., 3:] / 255, gemini[..., 3:] / 255
    alpha = pa * (1 - w) + ga * w
    rgb = (merged[..., :3] * pa * (1 - w) + gemini[..., :3] * ga * w) / np.maximum(alpha, 1e-6)
    out = rgba(rgb, alpha[..., 0] * 255)
    keep = weight == 0
    # Z 外必须逐像素等于现有 body：合成只在 Z 里发生
    out[keep] = body[keep]
    # Z 里剩下的零星碎点（原切片的抠图噪声）去掉
    labels, _ = nd.label(out[..., 3] > 0, np.ones((3, 3)))
    sizes = np.bincount(labels.ravel())
    specks = (sizes[labels] < 300) & zone & (out[..., 3] > 0)
    out[specks] = 0
    weight[specks] = 1
    new_under = under.copy()
    new_under[weight > .5] = 0
    info["zone_pixels"] = int(zone.sum())
    info["changed_pixels"] = int((weight > 0).sum())
    return out, new_under, weight > 0, info


def below_hem(shape):
    yy, xx = np.indices(shape)
    hem = np.interp(np.arange(shape[1]), *np.array(STAND_HEM, float).T)
    return (yy > hem[None, :]) & (xx >= STAND_HEM[0][0] - 24) & (xx <= STAND_HEM[-1][0]) & (
        (xx >= STAND_HEM[0][0]) | (yy > 1074))


def kick_slice(rig, side):
    """踢腿用的腿：原腿 + body 切片里属于腿的描边；裙边附近重铺到裙子里。"""
    shape = (rig.size[1], rig.size[0])
    yy, xx = np.indices(shape)
    leg = part_canvas(rig, "leg_" + side)
    solid = nd.binary_opening(leg[..., 3] > 40, iterations=3)
    leg[~nd.binary_dilation(solid, iterations=5)] = 0   # 两腿之间的抠图噪声线
    body = part_canvas(rig, "body")
    mine = below_hem(shape) & (body[..., 3] > 0) & ((xx < 540) if side == "l" else (xx >= 540))
    merged = Image.fromarray(leg)
    merged.alpha_composite(Image.fromarray(np.where(mine[..., None], body, 0).astype(np.uint8)))
    out = np.asarray(merged).copy()
    xs = np.flatnonzero(keep_run(out[LEG_CUT, :, 3] > 128))
    out[:LEG_CUT] = 0
    row = out[LEG_CUT, xs[0]:xs[-1] + 1].copy()
    skin = row[:, :3].max(-1) > 150
    tone = out[LEG_CUT:LEG_CUT + 6, :, :3][(out[LEG_CUT:LEG_CUT + 6, :, 1] < 200) & (out[LEG_CUT:LEG_CUT + 6, :, 0] > 220)
                                           & (out[LEG_CUT:LEG_CUT + 6, :, 3] > 250)]
    row[skin, :3] = np.median(tone, axis=0)
    out[LEG_TOP:LEG_CUT, xs[0]:xs[-1] + 1] = row
    return out


def keep_run(line):
    labels, count = nd.label(line)
    sizes = np.bincount(labels)
    sizes[0] = 0
    return labels == sizes.argmax()


def tucked_slices(rig, cut, bg):
    shape = bg.shape
    yy, xx = np.indices(shape)
    hem = np.interp(np.arange(shape[1]), *np.array(HEM, float).T)
    split = np.interp(np.arange(shape[0]), [p[1] for p in LEG_SPLIT], [p[0] for p in LEG_SPLIT])
    x0, y0, x1, y1 = LEG_BOX
    box = np.zeros(shape, bool)
    box[y0:y1, x0:x1] = True
    result = {}
    below = box & (yy > hem[None, :])
    for side in "lr":
        sign = 1 if side == "l" else -1
        mine = (xx - split[:, None]) * sign <= LEG_LINE_HALF
        mask = below & mine & ~bg
        mask = keep_largest(mask)
        alpha = cut[..., 3] * mask
        rgb = cut[..., :3].copy()
        # 裙子盖住的一段：把裙边下第 4 行往上铺到 LEG_TOP
        for x in range(x0, x1):
            ys = np.flatnonzero(mask[:, x])
            if not len(ys) or ys[0] > hem[x] + 3 or x < 408:
                continue
            src = ys[0] + 4
            if src >= shape[0] or not mask[src, x]:
                continue
            rgb[LEG_TOP:src, x] = rgb[src, x]
            alpha[LEG_TOP:src, x] = alpha[src, x]
        result[side] = rgba(rgb, alpha)
    return result


def insert_section(raw, section):
    """在最外层 ``}`` 前按字节插入 ``lift_variants``；先摘掉旧段，所以重跑结果一样。"""
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    base = strip_section(raw)
    end = base.rstrip().rfind(b"}")
    head, tail = base[:end].rstrip(), base[end:]
    body = json.dumps({KEY: section}, indent=1, ensure_ascii=False)
    inner = body[body.index("\n") + 1:body.rindex("\n")].replace("\n", eol.decode()).encode("utf-8")
    result = head + b"," + eol + inner + eol + tail
    if strip_section(result) != base:
        raise ValueError("lift_variants 插入后原有内容字节变了")
    before, after = json.loads(base), json.loads(result)
    if after.pop(KEY) != section or after != before:
        raise ValueError("lift_variants 插入后原有内容变了")
    return result


def strip_section(raw):
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    marker = b"," + eol + b' "' + KEY.encode() + b'":'
    at = raw.find(marker)
    if at < 0:
        return raw
    end = raw.rstrip().rfind(b"}")
    return raw[:at] + eol + raw[end:]


def hashes(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def build(rig, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    folder = rig.path.parent
    before = hashes(folder)
    raw_before = rig.path.read_bytes()
    size, shape = rig.size, (rig.size[1], rig.size[0])
    reference = load(REFERENCE, size)
    arm_masks = {s: part_canvas(rig, "arm_" + s)[..., 3] > 0 for s in "lr"}
    # 手臂切片里有零星的抠图碎点，不算手臂
    arms = np.zeros(shape, bool)
    for mask in arm_masks.values():
        arms |= keep_largest(mask)

    aligned, params, report = {}, {}, {"align": {}}
    for name, path in SOURCES.items():
        source = load(path, size)
        params[name] = fit_similarity(reference, source, FIT[name])
        aligned[name] = warp_affine(source.astype(np.float32), params[name], shape).clip(0, 255).astype(np.uint8)
        report["align"][name] = {"affine": [round(float(v), 5) for v in params[name]],
                                 "residual_offsets": [offset(reference, aligned[name], b) for b in FIT[name]]}
    cuts = {name: cutout(image) for name, image in aligned.items()}

    slices, masks = {}, {}
    body, under, zone, info = body_patch(rig, aligned["up"], *cuts["up"], arms)
    body_before = part_canvas(rig, "body")
    remnant = below_hem(shape)
    for s in "lr":
        slices[f"leg_{s}_kick"] = kick_slice(rig, s)
    body, under = body.copy(), under.copy()
    body[remnant] = under[remnant] = 0
    slices["body_lift"], slices["body_under_lift"] = body, under
    report["body_patch"] = info
    report["leg_remnant_pixels"] = int((remnant & (body_before[..., 3] > 0)).sum())

    report["arms"] = {}
    for name in SHAPES:
        src = "up" if name.endswith("up") else "limp"
        cut, bg = cuts[src]
        mask, alpha = arm_slice(name, aligned[src], cut, bg)
        slices[name] = rgba(cut[..., :3], alpha)
        masks[name] = mask
        report["arms"][name] = {"mask_pixels": int(mask.sum())}
    for s, image in tucked_slices(rig, *cuts["tucked"]).items():
        slices[f"leg_{s}_tucked"] = image
        report["arms"][f"leg_{s}_tucked"] = {"mask_pixels": int((image[..., 3] > 0).sum())}

    target = folder / FOLDER
    target.mkdir(exist_ok=True)
    section = {"sources": {n: {"file": p.as_posix(), "affine": [round(float(v), 6) for v in params[n]]}
                           for n, p in SOURCES.items()}, "parts": {}}
    meta = {"body_lift": ("body", "body"), "body_under_lift": ("body_under", "body")}
    for name, image in slices.items():
        box = Image.fromarray(image).getbbox()
        Image.fromarray(image).crop(box).save(target / f"{name}.png")
        replaces, layer = meta.get(name, (name[:5], "front" if name.endswith("_up") else "body"))
        entry = {"file": f"{FOLDER}/{name}.png", "replaces": replaces, "layer": layer,
                 "x": box[0], "y": box[1], "size": [box[2] - box[0], box[3] - box[1]]}
        if "pivot" in rig.parts[replaces]:
            entry["pivot"] = rig.parts[replaces]["pivot"]
        section["parts"][name] = entry
    rig.path.write_bytes(insert_section(raw_before, section))

    after = hashes(folder)
    changed = sorted(n for n in before if n != "rig.json" and not n.startswith(FOLDER + "/") and after.get(n) != before[n])
    added = sorted(n for n in after if n not in before)
    report["files"] = {"changed_originals": changed, "added": added}
    diff = np.any(slices["body_lift"] != body_before, -1)
    report["body_outside_zone_changed"] = int((diff & ~zone & ~remnant).sum())
    # 修补区外缘（羽化末端）与现有图的差：应平滑归零
    old_full = Image.fromarray(part_canvas(rig, "body_under"))
    old_full.alpha_composite(Image.fromarray(body_before))
    new_full = Image.fromarray(under)
    new_full.alpha_composite(Image.fromarray(slices["body_lift"]))
    step = np.abs(np.asarray(old_full).astype(int) - np.asarray(new_full).astype(int)).max(-1)
    border = nd.binary_dilation(zone, iterations=1) & ~zone & ~nd.binary_dilation(remnant, iterations=1)
    report["patch_border_max_diff"] = int(step[border].max()) if border.any() else 0
    report["ok"] = (not changed and report["body_outside_zone_changed"] == 0 and report["patch_border_max_diff"] <= 2)
    (out / "checks.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    np.savez_compressed(out / "aligned.npz", **aligned)
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    return 0 if build(Rig(DEFAULT_RIG), args.out)["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
