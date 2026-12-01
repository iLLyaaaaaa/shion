r"""3.5 S1：抬手版 ``arms_hold_up``（打字时和 ``arms_hold`` 来回切）。

.venv\Scripts\python -m tools.v3_typing build [--out build/v35-s1]

1. Gemini 抬手图按 ×1.2169 放大到 working-hold.png 的 1122×1402 坐标系，两图做差，只在手部范围里取遮罩，
   羽化后合成；遮罩外一律是原图字节。
2. 合成图用 rig.json ``hold.affine`` 变到 rig 画布（不重新拟合），走 ``v3_hold.hold_block`` 同一套流程，
   按 ``arms_hold`` 的固定框裁出来。
3. 只在“遮罩变到 rig 坐标再膨胀”的区域 R 里用新结果，R 外直接用现有 arms_hold.png 的像素。
4. 写 slices/arms_hold_up.png 和 rig.json ``hold.typing_up``（不进 ``parts``：现有渲染器会把所有 part 读进来并画出）。
只读 raw。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

from tools.v3_hold import PART, SOURCE, hold_block
from tools.v3_replace_expressions import warp_affine
from v3proto.render import DEFAULT_RIG, Rig

GEMINI = Path("assets/sprites/raw/v3/s7/working-hold-hand-up_gemini.jpg")
GEMINI_SCALE = 1.2169
OUT = Path("build/v35-s1")
FILE = "slices/arms_hold_up.png"
HAND = (340, 757, 519, 888)   # 原图坐标：手部差异范围（x0, y0, x1, y1）
PAD = 12                      # 找差异时向外扩
BLUR = 1.0
THRESHOLD = 40                # 同 v3_hold.THRESHOLD
OPEN = 2
MIN_BLOB = 200
GROW = 4
FEATHER = 1.3
RING = (6, 14)                # 校色用的遮罩外环（像素）
R_GROW = 12                   # rig 坐标里 R 的额外膨胀，盖住开闭运算的影响范围


def load_sources():
    with Image.open(SOURCE) as im:
        original = np.asarray(im.convert("RGB"))
    with Image.open(GEMINI) as im:
        size = (original.shape[1], original.shape[0])
        scaled = im.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    expected = (round(922 * GEMINI_SCALE), round(1152 * GEMINI_SCALE))
    if abs(expected[0] - size[0]) > 1 or abs(expected[1] - size[1]) > 1:
        raise ValueError(f"Gemini 缩放后尺寸 {expected} 与原图 {size} 不符")
    return original, np.asarray(scaled)


def hand_box(shape):
    x0, y0, x1, y1 = HAND
    box = np.zeros(shape[:2], bool)
    box[max(0, y0 - PAD):y1 + PAD, max(0, x0 - PAD):x1 + PAD] = True
    return box


def hard_mask(original, gemini):
    a = nd.gaussian_filter(original.astype(np.float32), (BLUR, BLUR, 0))
    b = nd.gaussian_filter(gemini.astype(np.float32), (BLUR, BLUR, 0))
    delta = np.abs(a - b).max(-1)
    box = hand_box(original.shape)
    mask = (delta > THRESHOLD) & box
    mask = nd.binary_opening(mask, iterations=OPEN)
    labels, _ = nd.label(mask)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    mask = np.isin(labels, np.flatnonzero(sizes >= MIN_BLOB))
    mask = nd.binary_fill_holes(mask)
    mask = nd.binary_dilation(mask, iterations=GROW) & box
    return mask, box


def color_match(original, gemini, mask, box):
    """遮罩外环上把 Gemini 按通道对齐到原图（均值 + 限幅的标准差比）。"""
    ring = nd.binary_dilation(mask, iterations=RING[1]) & ~nd.binary_dilation(mask, iterations=RING[0]) & box
    src = gemini[ring].astype(np.float64)
    ref = original[ring].astype(np.float64)
    gain = np.clip(ref.std(0) / np.maximum(src.std(0), 1e-6), 0.9, 1.1)
    offset = ref.mean(0) - src.mean(0) * gain
    matched = np.clip(gemini.astype(np.float64) * gain + offset, 0, 255)
    before = float(np.abs(src.mean(0) - ref.mean(0)).max())
    after = float(np.abs((src * gain + offset).mean(0) - ref.mean(0)).max())
    info = {"ring_pixels": int(ring.sum()), "gain": [round(float(v), 4) for v in gain],
            "offset": [round(float(v), 2) for v in offset],
            "mean_diff_before": round(before, 2), "mean_diff_after": round(after, 2)}
    return matched, info


def feather(mask, box):
    alpha = nd.gaussian_filter(mask.astype(np.float64), FEATHER)
    alpha[nd.binary_erosion(mask, iterations=2)] = 1.0
    alpha[alpha < 0.02] = 0.0
    alpha[~box] = 0.0
    return alpha


def composite(original, matched, alpha):
    out = original.copy()
    inside = alpha > 0
    a = alpha[inside][:, None]
    out[inside] = np.clip(np.rint(original[inside] * (1 - a) + matched[inside] * a), 0, 255).astype(np.uint8)
    return out


def frame_of(rig):
    part = rig.parts[PART]
    return part["x"], part["y"], part["size"][0], part["size"][1]


def crop(full, rig):
    x, y, w, h = frame_of(rig)
    return full[y:y + h, x:x + w]


def build(rig, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(rig.path.read_text(encoding="utf-8"))
    params = np.array(data["hold"]["affine"], float)
    shape = (rig.size[1], rig.size[0])

    original, gemini = load_sources()
    mask, box = hard_mask(original, gemini)
    matched, match_info = color_match(original, gemini, mask, box)
    alpha = feather(mask, box)
    merged = composite(original, matched, alpha)
    outside = alpha == 0
    source_outside_same = bool((merged[outside] == original[outside]).all())

    with Image.open(rig.path.parent / rig.parts[PART]["file"]) as im:
        current = np.asarray(im.convert("RGBA"))
    x, y, w, h = frame_of(rig)

    # 复现：原图 + 存档仿射 + hold_block，与现有 arms_hold.png 比较
    replay, _ = hold_block(rig, warp_affine(original, params, shape))
    replay_crop = crop(replay, rig)
    replay_diff = np.any(replay_crop != current, -1)

    block, _ = hold_block(rig, warp_affine(merged, params, shape))
    block_crop = crop(block, rig)
    outside_frame = int((block[..., 3] > 0).sum() - (block_crop[..., 3] > 0).sum())

    region_full = warp_affine(alpha[..., None], params, shape, cval=0)[..., 0] > 0.01
    region_full = nd.binary_dilation(region_full, iterations=R_GROW)
    region = crop(region_full, rig)
    up = np.where(region[..., None], block_crop, current).astype(np.uint8)
    up[up[..., 3] == 0] = 0

    diff = np.any(up != current, -1)
    ys, xs = np.nonzero(diff)
    edge = region & ~nd.binary_erosion(region, iterations=2)
    seam = np.abs(block_crop.astype(int) - current.astype(int)).max(-1)[edge]
    report = {
        "frame": [x, y, w, h],
        "hand_mask_pixels_source": int(mask.sum()),
        "feather_pixels_source": int((alpha > 0).sum()),
        "source_outside_mask_identical": source_outside_same,
        "color_match": match_info,
        "region_pixels": int(region.sum()),
        "outside_region_diff_pixels": int((diff & ~region).sum()),
        "inside_region_diff_pixels": int((diff & region).sum()),
        "diff_bbox_in_frame": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else None,
        "block_pixels_outside_frame": outside_frame,
        "replay_diff_pixels_total": int(replay_diff.sum()),
        "replay_diff_pixels_outside_region": int((replay_diff & ~region).sum()),
        "replay_diff_pixels_on_region_edge": int((replay_diff & edge).sum()),
        "seam_edge_pixels": int(edge.sum()),
        "seam_max_channel_diff": int(seam.max()) if seam.size else 0,
        "seam_p95_channel_diff": float(np.percentile(seam, 95)) if seam.size else 0.0,
        "transparent_px_down": int((current[..., 3] == 0).sum()),
        "transparent_px_up": int((up[..., 3] == 0).sum()),
    }

    target = rig.path.parent / FILE
    Image.fromarray(up, "RGBA").save(target)
    data["hold"]["typing_up"] = {"file": FILE, "replaces": PART, "source": GEMINI.as_posix(),
                                 "scale": GEMINI_SCALE}
    rig.path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    previews(rig, current, up, region, out)
    (out / "checks-arms.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return report


def previews(rig, down, up, region, out):
    """按下 / 抬手两帧画在完整人物上：并排图和闪烁 GIF。"""
    original = rig.images[PART]
    frames = []
    try:
        for image in (down, up):
            rig.images[PART] = Image.fromarray(image, "RGBA")
            figure = Image.new("RGBA", rig.size, "#8a8f98")
            figure.alpha_composite(rig.rest("neutral", arms="hold"))
            frames.append(figure.crop((180, 520, 940, 1060)).convert("RGB"))
    finally:
        rig.images[PART] = original
    w, h = frames[0].size
    side = Image.new("RGB", (w * 2 + 10, h), "#ddd")
    side.paste(frames[0], (0, 0))
    side.paste(frames[1], (w + 10, 0))
    side.save(out / "arms-compare.png")
    frames[0].save(out / "arms-flicker.gif", save_all=True, append_images=[frames[1]], duration=350, loop=0)
    x, y, w, h = frame_of(rig)
    outline = Image.fromarray(np.where(region[..., None], up[..., :3], (up[..., :3] // 3)).astype(np.uint8))
    outline.save(out / "arms-region.png")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if args.cmd == "build":
        build(Rig(DEFAULT_RIG), args.out)


if __name__ == "__main__":
    main()
