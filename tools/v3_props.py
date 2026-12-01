r"""3.5 S1：从 props-sheet_gpt.png（2×2，纯绿底）切出四个道具。

.venv\Scripts\python -m tools.v3_props build [--out build/v35-s1]

抠绿：绿色程度 k = G − max(R,B)；只有和格子边缘相连（或面积很大）的绿色才算背景，
终端窗口上的绿色圆点这类小块不会被抠掉。背景边缘一带按 k 线性给 alpha，再去溢色、收缩 1 像素。
输出 assets/sprites/v3/props/{book,magnifier,terminal,telescope}.png（长边 192）。只读 raw。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

SHEET = Path("assets/sprites/raw/v3/s7/props-sheet_gpt.png")
TARGET = Path("assets/sprites/v3/props")
OUT = Path("build/v35-s1")
NAMES = ("book", "magnifier", "terminal", "telescope")  # 阅读顺序：左上、右上、左下、右下
K_SOLID, K_CLEAR = 20, 90        # k ≤ 20 不透明，k ≥ 90 全透明
K_SEED = 60                      # 背景种子
BIG_BLOB = 5000                  # 不碰边但很大的绿块也算背景
BAND = 4                         # 背景外这么宽的一带才做软 alpha 和去溢色
SPILL_MARGIN = 4
MIN_PIECE = 0.005                # 小于格子面积 0.5% 的碎块去掉
MARGIN = 0.04
LONG_EDGE = 192
GREEN_EDGE = 16                  # 自检：G 比 max(R,B) 高出这么多算“绿边”
BACKGROUNDS = {"white": (255, 255, 255), "dark": (43, 43, 43)}


def greenness(rgb):
    rgb = rgb.astype(np.int16)
    return rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])


def background(rgb):
    k = greenness(rgb)
    seed = k > K_SEED
    labels, _ = nd.label(seed)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    sizes = np.bincount(labels.ravel())
    keep = set(border.tolist()) | set(np.flatnonzero(sizes >= BIG_BLOB).tolist())
    keep.discard(0)
    return np.isin(labels, list(keep)), k


def key(cell):
    """格子 RGB → 抠好的 RGBA。"""
    bg, k = background(cell)
    near = nd.binary_dilation(bg, iterations=BAND) & ~bg
    alpha = np.full(k.shape, 255.0)
    alpha[bg] = 0
    soft = np.clip((K_CLEAR - k[near]) / (K_CLEAR - K_SOLID), 0, 1) * 255
    alpha[near] = soft
    rgb = cell.astype(np.int16).copy()
    cap = np.maximum(rgb[..., 0], rgb[..., 2]) + SPILL_MARGIN
    spill = near | bg
    rgb[..., 1][spill] = np.minimum(rgb[..., 1][spill], cap[spill])
    alpha = nd.minimum_filter(alpha, size=3)          # 收缩 1 像素
    labels, _ = nd.label(alpha > 0)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    alpha[~np.isin(labels, np.flatnonzero(sizes >= MIN_PIECE * alpha.size))] = 0
    out = np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out


def fit(rgba):
    """裁到内容框、留边距、预乘后缩到长边 LONG_EDGE。"""
    x0, y0, x1, y1 = Image.fromarray(rgba).getbbox()
    content = rgba[y0:y1, x0:x1]
    h, w = content.shape[:2]
    pad = round(max(w, h) * MARGIN)
    canvas = np.zeros((h + 2 * pad, w + 2 * pad, 4), np.uint8)
    canvas[pad:pad + h, pad:pad + w] = content
    scale = LONG_EDGE / max(canvas.shape[:2])
    size = (max(1, round(canvas.shape[1] * scale)), max(1, round(canvas.shape[0] * scale)))
    a = canvas[..., 3:4].astype(np.float32) / 255
    premul = np.dstack([canvas[..., :3] * a, canvas[..., 3:4]]).astype(np.float32)
    channels = [np.asarray(Image.fromarray(premul[..., c]).resize(size, Image.Resampling.LANCZOS))
                for c in range(4)]
    alpha = np.clip(channels[3], 0, 255)
    rgb = np.stack(channels[:3], -1)
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(alpha[..., None] > 0, rgb / (alpha[..., None] / 255), 0)
    out = np.dstack([np.clip(rgb, 0, 255), alpha]).round().astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out


def green_stats(rgba):
    rgb, a = rgba[..., :3].astype(np.int16), rgba[..., 3]
    green = rgb[..., 1] > np.maximum(rgb[..., 0], rgb[..., 2]) + GREEN_EDGE
    semi = (a > 0) & (a < 255)
    edge = (a == 255) & nd.binary_dilation(a < 255, iterations=2)
    return {"semi_pixels": int(semi.sum()), "semi_green": int((semi & green).sum()),
            "opaque_edge_pixels": int(edge.sum()), "opaque_edge_green": int((edge & green).sum()),
            "opaque_green_total": int(((a == 255) & green).sum())}


def hair_color():
    from v3proto.render import DEFAULT_RIG
    part = json.loads(DEFAULT_RIG.read_text(encoding="utf-8"))["parts"]["back_hair"]
    with Image.open(DEFAULT_RIG.parent / part["file"]) as im:
        pixels = np.asarray(im.convert("RGBA"))
    return tuple(int(v) for v in np.median(pixels[pixels[..., 3] == 255][:, :3], 0))


def previews(images, out):
    backgrounds = {**BACKGROUNDS, "hair": hair_color()}
    cell = LONG_EDGE + 16
    sheet = Image.new("RGB", (cell * len(images), cell * len(backgrounds)))
    for row, color in enumerate(backgrounds.values()):
        for col, image in enumerate(images.values()):
            tile = Image.new("RGBA", (cell, cell), color + (255,))
            pic = Image.fromarray(image, "RGBA")
            tile.alpha_composite(pic, ((cell - pic.width) // 2, (cell - pic.height) // 2))
            sheet.paste(tile.convert("RGB"), (col * cell, row * cell))
    sheet.save(out / "props-preview.png")
    return backgrounds


def build(out=OUT, target=TARGET):
    out.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True, exist_ok=True)
    with Image.open(SHEET) as im:
        sheet = np.asarray(im.convert("RGB"))
    h, w = sheet.shape[:2]
    bg, _ = background(sheet)
    report = {"sheet": [w, h],
              "content_on_midlines": int((~bg[:, w // 2]).sum() + (~bg[h // 2, :]).sum())}
    images = {}
    for index, name in enumerate(NAMES):
        row, col = divmod(index, 2)
        cell = sheet[row * h // 2:(row + 1) * h // 2, col * w // 2:(col + 1) * w // 2]
        keyed = key(cell)
        image = fit(keyed)
        Image.fromarray(image, "RGBA").save(target / f"{name}.png", optimize=True)
        images[name] = image
        report[name] = {"size": [image.shape[1], image.shape[0]],
                        "bytes": (target / f"{name}.png").stat().st_size,
                        "keyed_full_res": green_stats(keyed), "final": green_stats(image)}
    backgrounds = previews(images, out)
    report["preview_backgrounds"] = {k: list(v) for k, v in backgrounds.items()}
    (out / "checks-props.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if args.cmd == "build":
        build(args.out)


if __name__ == "__main__":
    main()
