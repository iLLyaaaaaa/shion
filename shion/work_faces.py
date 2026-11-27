"""工作小动作用到的派生表情：在内存里替换嘴、下移眼部件，沿用 V3 底板和刘海遮罩。

load_rig 时一次注册好 WORK_FACES；之后 face_alias 只是查名字。
嘴部件读 assets/sprites/v3/parts/mouth_*.png（打包清单见 tools/v3_bundle_files.py）。
"""
from __future__ import annotations

from PIL import Image

from shion.work_motion import FOCUS_EYE_DROP, Face
from v3proto.face import brows_image, register_plate_variant

MOUTH_K = 33 / 80    # 与 tools/v3_s0_faces.MOUTH_K 相同（运行时不依赖素材工具）
MOUTH_NAMES = ("pout", "smile", "wavy")
ALIAS_PREFIX = "preview_"  # 派生表情名前缀（沿用原型的名字，缓存键和预览输出不变）
EYE_DROP = int(FOCUS_EYE_DROP + 0.5)
# (表情, 眼部下移)。眼部下移只对 neutral 生效；其余表情的 0 即 face_alias 的实际结果
WORK_FACES = (
    (Face(), EYE_DROP),                    # 专注常驻
    (Face(mouth="pout"), 0),               # 思考
    (Face(mouth="pout"), EYE_DROP),
    (Face(base="happy", mouth="smile"), 0),  # 成功
    (Face(base="surprised", mouth="wavy"), 0),  # 失败
    (Face(mouth="wavy"), 0),               # 冷却内再失败
    (Face(mouth="wavy"), EYE_DROP),
)


def centered(image: Image.Image, x: float, y: float) -> tuple[Image.Image, tuple[int, int]]:
    return image, (round(x - image.width / 2), round(y - image.height / 2))


def region_box(region) -> tuple[int, int, int, int]:
    xs, ys = zip(*region)
    return min(xs), min(ys), max(xs), max(ys)


def feature(rig, name: str, scale: float) -> Image.Image:
    with Image.open(rig.path.parent / "parts" / f"{name}.png") as asset:
        image = asset.convert("RGBA")
    return image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)


def alias_name(face: Face, eye_drop: int) -> str:
    """face_alias 会返回的表情名（不改 rig）。"""
    if face.base != "neutral":
        eye_drop = 0
    if face.mouth is None and not eye_drop:
        return face.base
    return f"{ALIAS_PREFIX}{face.base}_{face.mouth}_{eye_drop}"


def face_alias(rig, face: Face, eye_drop: int) -> str:
    """在内存替换嘴、调整眼部件位置，继续使用 V3 底板和刘海遮罩。"""
    if face.base != "neutral":
        eye_drop = 0
    alias = alias_name(face, eye_drop)
    if alias == face.base or alias in rig.faces:
        return alias

    parts = rig.data["expression_sources"].get(face.base, rig.data["expression_sources"]["neutral"])
    regions = parts["regions"]
    old_mouth = f"expr_{face.base}_mouth"
    mouth = rig.parts[old_mouth]
    combined = Image.new("RGBA", rig.size)
    if face.mouth is None:
        combined.alpha_composite(rig.images[old_mouth], (mouth["x"], mouth["y"]))
    else:
        x0, y0, x1, y1 = region_box(regions["mouth"])
        combined.alpha_composite(*centered(feature(rig, f"mouth_{face.mouth}", MOUTH_K),
                                            (x0 + x1) / 2, (y0 + y1) / 2))
    if face.mouth is not None:
        brows = brows_image(rig, face.base)
        if brows:
            combined.alpha_composite(*brows)
    bounds = combined.getbbox()
    for role in ("eye_l", "eye_r", "mouth"):
        original = f"expr_{face.base}_{role}"
        key = f"expr_{alias}_{role}"
        part = dict(rig.parts[original], variant=alias)
        if role == "mouth":
            image = combined.crop(bounds)
            part.update(x=bounds[0], y=bounds[1], size=list(image.size))
        else:
            image = rig.images[original]
            part["y"] += eye_drop
            bx, by = part["blink_pivot"]
            part["blink_pivot"] = [bx, by + eye_drop]
        rig.parts[key] = part
        rig.images[key] = image
        rig.order.append(key)
    rig.faces += (alias,)
    if face.base in getattr(rig, "cheek_images", {}):
        # 脸型和底板没变，捏脸素材直接用原表情的（同一批图像对象，不多占内存）
        rig.cheek_images[alias] = rig.cheek_images[face.base]
    register_plate_variant(rig, alias, face.base)
    return alias


def register_work_faces(rig) -> tuple[str, ...]:
    return tuple(face_alias(rig, face, drop) for face, drop in WORK_FACES)
