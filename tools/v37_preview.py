r"""3.7 S1：拎起新动作的 GIF 和静帧（build/v37-s1/）。

.venv\Scripts\python -m tools.v37_preview [--only still,cheek,gif] [--out build/v37-s1]

{left,right}/*.gif 是 0.3 倍 rig；{left,right}/actual/*.gif 是诗音实际大小（200 高 × DPR 1.5，直接按那个比例出纹理，
不从大图缩）。
"""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path("build/v37-s1")
FPS = 25
BIG = .30


def sizes(rig):
    """输出目录 -> 纹理比例；actual 与诗音 200 高、DPR 1.5 用同一个公式。"""
    from shion.v3_display import texture_scale
    box = rig.rest("smug").getbbox()
    return {"": BIG, "actual": texture_scale(200, 1.5, box[3] - box[1])}


PADDING = (300, 260, 300, 90)
BG = "#8a8f98"


def flatten(image, background):
    out = Image.new("RGBA", image.size, background)
    out.alpha_composite(image)
    return out.convert("RGB")


def ease(u):
    u = max(0., min(1., u))
    return u * u * (3 - 2 * u)


# 每个场景：时长，t -> (x, y) 或 None（松手）
def grab_hold(t):
    return (60 * ease(t / .5), -110 * ease(t / .5))


def swing(t):
    y = -110 * ease(t / .4)
    if t < .5:
        return 0., y
    if t < 2.5:
        return 170 * math.sin((t - .5) * math.tau * .5), y
    return 0., y


def up_down(t):
    if t < 3.2:
        return 0., -15 * ease(t / .3)
    if t < 3.45:
        return 0., -15 - 200 * ease((t - 3.2) / .25)
    if t < 4.4:
        return 0., -215.
    if t < 5.0:
        return 0., -215 + 200 * ease((t - 4.4) / .6)
    return 0., -15.


def shake(t):
    y = -110 * ease(t / .4)
    if .6 <= t < 2.4:
        return 120 * math.sin((t - .6) * math.tau * 1.7), y
    return 0., y


def land(height):
    def path(t):
        return None if t >= .9 else (40 * ease(t / .5), -height * ease(t / .5))
    return path


SCENES = {"grab-hold": (6., grab_hold), "swing": (5.5, swing), "up-down": (6.2, up_down), "shake": (4.5, shake),
          "land-normal": (4., land(90.)), "land-far": (4.8, land(215.))}


def simulate(renderer, duration, path, side, params=None, padding=PADDING):
    from v3proto.animation import Animator, Settings
    from v3proto.lift import LiftParams
    from v3proto.render import to_pil
    settings = Settings(expression="neutral", lift_motion=True, lift_params=params or LiftParams())
    a = Animator(settings, seed=7, now=0., star_seed=3)
    pivot = (325., 586.) if side == "left" else (740., 586.)
    frames, lead = [], .4
    released = False
    for i in range(round((duration + lead) * 100)):
        t = (i + 1) / 100
        if abs(t - lead) < 1e-6:
            a.begin_lift(pivot, now=t, cheek=True)
        elif t > lead and not released:
            point = path(t - lead)
            if point is None:
                a.release_lift(now=t)
                released = True
            else:
                a.move_lift(point, point[0] * .2, now=t)
        pose = a.advance(.01, now=t)
        if i % (100 // FPS) == 0:
            frames.append(flatten(to_pil(renderer.render(settings, pose, padding=padding)), BG))
    return frames, a


def save_gif(frames, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    palette = frames[len(frames) // 2].quantize(200, dither=Image.Dither.NONE)
    images = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    images[0].save(path, save_all=True, append_images=images[1:], duration=1000 // FPS, loop=0)


def row(images, labels=None):
    h = max(i.height for i in images)
    out = Image.new("RGB", (sum(i.width for i in images), h + (16 if labels else 0)), "white")
    x = 0
    for k, image in enumerate(images):
        out.paste(image, (x, 16 if labels else 0))
        if labels:
            ImageDraw.Draw(out).text((x + 4, 2), labels[k], fill="black")
        x += image.width
    return out


def stills(renderers, out):
    from v3proto.animation import Pose, Settings
    from v3proto.render import to_pil
    from v3proto.lift import LiftParams
    settings = Settings(expression="neutral", blink=False)
    poses = {"arms-up": Pose(body_scale=1.0001, arm_art=(("up", 1.),), leg_art=(("kick", 1.),)),
             "arms-limp": Pose(body_scale=1.0001, arm_art=(("limp", 1.),), leg_art=(("kick", 1.),)),
             "legs-tucked": Pose(body_scale=1.0001, arm_art=(("limp", 1.),), leg_art=(("tucked", 1.),))}
    for size, renderer in renderers["left"].items():
        folder = out / size if size else out
        folder.mkdir(parents=True, exist_ok=True)
        for name, pose in poses.items():
            for label, color in (("white", "white"), ("dark", "#202226")):
                before = flatten(to_pil(renderer.render(settings, Pose())), color)
                after = flatten(to_pil(renderer.render(settings, pose)), color)
                row([before, after]).save(folder / f"still-{name}-{label}.png")
        faces = []
        for face in ("teary", "bored"):
            frames, _ = simulate(renderer, 4.2, grab_hold, "left", LiftParams(limp_face=face))
            faces.append(frames[-1])
        row(faces, ["teary", "bored"]).save(folder / "face-compare.png")


PULLS = ((0., 0.), (0., -24.), (-60., -12.), (-120., 0.))


def cheeks(renderers, out):
    from v3proto.animation import Pose, Settings
    from v3proto.lift import LiftParams, arm_clearance
    from v3proto.render import to_pil
    settings = Settings(expression="neutral", blink=False)
    for side, group in renderers.items():
        for size, renderer in group.items():
            folder = out / side / size if size else out / side
            folder.mkdir(parents=True, exist_ok=True)

            def frame(pull, swing=0.):
                art = (("up", 1.),)
                pose = Pose(pinch_delta=pull, reaction_face="angry", reaction_base="neutral",
                            arm_art=art, leg_art=(("kick", 1.),),
                            arm_swing=arm_clearance((swing, -swing), art, -pull[0], LiftParams()))
                return flatten(to_pil(renderer.render(settings, pose)), BG)

            row([frame(p) for p in PULLS], [str(p) for p in PULLS]).save(folder / "cheek-stretch.png")
            frames = []
            for i in range(FPS * 4):
                t = i / FPS
                pull = -120 * (.5 - .5 * math.cos(math.tau * t / 4))
                frames.append(frame((pull, -24 + pull * -.2), 8 * math.sin(math.tau * 5 * t)))
            save_gif(frames, folder / "cheek-stretch.gif")


def gifs(renderers, out):
    for side, group in renderers.items():
        for size, renderer in group.items():
            for name, (duration, path) in SCENES.items():
                frames, _ = simulate(renderer, duration, path, side)
                save_gif(frames, (out / side / size if size else out / side) / f"{name}.gif")
                print(side, size or "0.3", name, len(frames), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--only", default="still,cheek,gif")
    args = parser.parse_args(argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from v3proto.render import Renderer, Rig
    renderers = {}
    for side in ("left", "right"):
        rig = Rig(cheek_side=side)
        renderers[side] = {size: Renderer(rig, scale) for size, scale in sizes(rig).items()}
    for name, run in (("still", stills), ("cheek", cheeks), ("gif", gifs)):
        if name in args.only.split(","):
            run(renderers, args.out)
    del app


if __name__ == "__main__":
    main()
