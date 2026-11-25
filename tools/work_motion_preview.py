r"""离屏生成工作小动作 GIF，使用 README 英雄图的 V3 动画器、渲染器和卡片。

运行：.venv\Scripts\python tools\work_motion_preview.py [片段] [--seed 42]
默认输出到 build/work-motion/。只消费脚本中的合成 Claude Code 事件。
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import groupby
import math
import os
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shion.v3_display import NECK_TO_HIP, arms_for, state_pose, texture_scale
from shion.v3_layers import affine_ok, render_affine
from shion.v3_prewarm import quantize_eye
from shion.work_motion import (FOCUS_EXIT, FOCUS_GRACE, SPARK_GLOW, SPARK_GLOW_RADIUS, SPARK_HAND_OFFSETS,
                               SPARK_OUTLINE, SPARK_OUTLINE_PX, THINK_DOT_COUNT, TILT_HOLD, TILT_IN,
                               Face, Motion, WorkMotion, YAWN_AFTER)
from tools.make_media import HERO_SIZE, SCALE, card, downsample, media_application, pil_image
from tools.v3_s0_faces import MOUTH_K
from v3proto.animation import Animator, Settings
from v3proto.face import brows_image
from v3proto.motion import transform_point
from v3proto.render import Renderer

FPS = 30
GIF_LIMIT = 5_000_000
OUTPUT = ROOT / "build" / "work-motion"
FIGURE_HEIGHT = 260
VIEWPORT = (360 * SCALE, 310 * SCALE)
FOOT = (VIEWPORT[0] // 2, 286 * SCALE)  # 卡片内的脚底固定在 y=311
FOOTER_Y = 319 * SCALE
WARMUP_END = -12.0
SESSION_YAWN_GAP = (40.0, 40.0)  # 让半睁眼也装进 60 秒，真实默认间隔仍为 4～6 分钟
PRE, POST, FAIL, STOP = "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop"
CLIPS = ("focus", "tilt", "thinking", "success", "failure", "tired", "session", "focus-left")
FOCUS_TOOL_END = 6.0
FOCUS_REST_AT = FOCUS_TOOL_END + FOCUS_GRACE + FOCUS_EXIT
FOCUS_REST_LENGTH = 1.0


@dataclass(frozen=True)
class Hook:
    at: float
    kind: str
    tool_id: str
    tool: str


@dataclass
class PreviewClock:
    now: float

    def __call__(self) -> float:
        return self.now


def tool(start: float, end: float, name: str, tool_id: str, *, failure: bool = False) -> tuple[Hook, Hook]:
    return Hook(start, PRE, tool_id, name), Hook(end, FAIL if failure else POST, tool_id, name)


def tool_chain(start: float, *, end: float = 6.0) -> tuple[Hook, ...]:
    return (
        *tool(start, start + 1.2, "Read", "read"),
        *tool(start + 1.3, start + 2.6, "Grep", "grep"),
        *tool(start + 2.8, start + 4.1, "Edit", "edit"),
        *tool(start + 4.3, start + end, "Bash", "bash"),
    )


def frames_for(times: Iterable[float], events: tuple[Hook, ...], seed: int, *,
               session: bool = False):
    clock = PreviewClock(min(0.0, events[0].at))
    options = {"yawn_gap": SESSION_YAWN_GAP} if session else {}
    motion = WorkMotion(clock, seed=seed, **options)
    label = ""
    pending = iter(events)
    event = next(pending, None)
    for time in times:
        while event is not None and event.at <= time:
            clock.now = event.at
            motion.event(event.kind, tool_id=event.tool_id)
            label = f"{event.kind}  {event.tool}".strip()
            event = next(pending, None)
        clock.now = time
        yield motion.sample(), label


def frame_times(seconds: float) -> Iterable[float]:
    return (frame / FPS for frame in range(math.ceil(seconds * FPS)))


def tilts(seed: int) -> list[tuple[Motion, str]]:
    # 真实调度器继续走时钟。只截取两个方向不同的完整动作及各自前后的停顿。
    last_side = None
    clips = []
    samples = frames_for(frame_times(20 * 60), tool(0.0, 1.2, "Read", "read"), seed)
    before = [(Motion(), "")] * round(0.35 * FPS)
    after = [(Motion(), "")] * round(0.45 * FPS)
    for action, group in groupby(samples, key=lambda sample: sample[0].short):
        if action != "tilt":
            continue
        frames = list(group)
        peak = frames[round((TILT_IN + TILT_HOLD / 2) * FPS)][0].head_roll
        side = math.copysign(1.0, peak)
        if side != last_side:
            clips.extend([*before, *frames, *after])
            if last_side is not None:
                return clips
            last_side = side
    raise RuntimeError("模拟期间没有出现两个方向的歪头")


def simulation(name: str, seed: int) -> list[tuple[Motion, str]]:
    match name:
        case "focus" | "focus-left":
            # 预热成功触发冷却，让此片段专门演示专注和键盘特效。
            events = (*tool(-18.0, WARMUP_END, "Bash", "warmup"),
                      *tool_chain(0.0, end=FOCUS_TOOL_END))
            return list(frames_for(frame_times(FOCUS_REST_AT + FOCUS_REST_LENGTH), events, seed))
        case "tilt":
            return tilts(seed)
        case "thinking":
            return list(frames_for(frame_times(28.8), tool(0.0, 25.0, "Bash", "build"), seed))
        case "success":
            times = (0.0, *(5.0 + at for at in frame_times(3.2)))
            return list(frames_for(times, tool(0.0, 6.0, "Bash", "test"), seed))[1:]
        case "failure":
            events = (*tool(0.0, 1.2, "Bash", "build", failure=True),
                      *tool(3.0, 3.9, "Bash", "retry", failure=True))
            return list(frames_for(frame_times(6.2), events, seed))
        case "tired":
            # 从连续工作 29:58.5 起播，哈欠播完后快进到半睁眼的时间点。
            events = (*tool(-YAWN_AFTER + 1.5, WARMUP_END, "Bash", "warmup"),
                      *tool(0.0, 4.8, "Read", "read"))
            times = (*frame_times(5.0), *(201.5 + at for at in frame_times(2.6)))
            return list(frames_for(times, events, seed))
        case "session":
            # 正常顺序配对所有事件。预热计入连续工作，60 秒画面使用真实的短动作间隔。
            events = (
                *tool(-YAWN_AFTER + 22.0, WARMUP_END, "Bash", "warmup"),
                *tool_chain(5.0, end=12.5),
                *tool(31.5, 57.1, "Bash", "build"),
                *tool(57.55, 57.85, "Bash", "verify", failure=True),
                Hook(59.2, STOP, "", ""),
            )
            return list(frames_for(frame_times(60.0), events, seed, session=True))
        case _:
            raise ValueError(name)


def centered(image: Image.Image, x: float, y: float) -> tuple[Image.Image, tuple[int, int]]:
    return image, (round(x - image.width / 2), round(y - image.height / 2))


def region_box(region) -> tuple[int, int, int, int]:
    xs, ys = zip(*region)
    return min(xs), min(ys), max(xs), max(ys)


def feature(rig, name: str, scale: float) -> Image.Image:
    with Image.open(rig.path.parent / "parts" / f"{name}.png") as asset:
        image = asset.convert("RGBA")
    return image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)


def face_alias(rig, face: Face, eye_drop: int) -> str:
    """在内存替换嘴、调整眼部件位置，继续使用 V3 底板和刘海遮罩。"""
    if face.base not in ("neutral", "tired"):
        eye_drop = 0
    if face.mouth is None and not eye_drop:
        return face.base
    alias = f"preview_{face.base}_{face.mouth}_{eye_drop}"
    if alias in rig.faces:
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
    return alias


def draw_thinking(view: Image.Image, dots: int) -> None:
    draw = ImageDraw.Draw(view)
    draw.ellipse(tuple(v * SCALE for v in (274, 89, 279, 94)), fill="#DFCCC2")
    draw.ellipse(tuple(v * SCALE for v in (280, 81, 287, 88)), fill="#DFCCC2")
    draw.rounded_rectangle(tuple(v * SCALE for v in (288, 54, 304 + 11 * THINK_DOT_COUNT, 83)),
                           radius=11 * SCALE, fill="#FFFFFF", outline="#DCC8BB", width=SCALE)
    for i in range(dots):
        x = 301 + i * 11
        draw.ellipse(tuple(v * SCALE for v in (x - 2, 66, x + 2, 70)), fill="#88596B")


ACTION_LABELS = {
    "tilt": "歪头", "success": "成功点头", "failure": "失败受惊", "repeat_failure": "波浪嘴",
    "yawn": "哈欠", "half_eye": "半睁眼",
}


def draw_caption(frame: Image.Image, font, index: int, event: str, motion: Motion) -> None:
    labels = []
    if motion.focus:
        labels.append("专注")
    if motion.thinking:
        labels.append("思考")
    if motion.short:
        labels.append(ACTION_LABELS[motion.short])
    minutes, seconds = divmod(index // FPS, 60)
    draw = ImageDraw.Draw(frame)
    draw.line((24 * SCALE, FOOTER_Y - SCALE, 456 * SCALE, FOOTER_Y - SCALE), fill="#D9D1C7", width=SCALE)
    draw.text((26 * SCALE, 329 * SCALE), f"{minutes:02d}:{seconds:02d}    事件  {event}",
              font=font, anchor="lt", fill="#594550")
    draw.text((454 * SCALE, 329 * SCALE), f"动作  {' / '.join(labels) or '呼吸'}",
              font=font, anchor="rt", fill="#594550")


class Preview:
    def __init__(self, side: str, seed: int, *, still_tail: bool = False, caption: bool = False):
        from shion.v3_window import load_rig

        self.rig = load_rig(side)
        _, top, _, bottom = self.rig.v3_visible
        scale = texture_scale(FIGURE_HEIGHT, SCALE, bottom - top)
        self.renderer = Renderer(self.rig, scale)
        self.settings = Settings(expression="neutral", pinch=False, sway=False,
                                 blink=not still_tail, arms=arms_for("working"))
        self.animator = Animator(self.settings, seed=seed)
        self.working = state_pose("working")
        self.still_tail = still_tail
        self.rest_frame = None
        self.spark_side = -1 if side == "right" else 1
        self.font = None
        if caption:
            fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            self.font = ImageFont.truetype(str(fonts / "msyh.ttc"), 12 * SCALE)

    def frame(self, index: int, motion: Motion, event: str) -> Image.Image:
        if self.rest_frame is not None:
            return self.rest_frame
        pose = self.working.apply(self.animator.advance(1 / FPS if index else 0.0))
        eye_drop = int(motion.eye_drop + 0.5)
        settings = replace(self.settings, expression=face_alias(self.rig, motion.face, eye_drop))
        hair = {name: motion.hair for name in ("bangs", "side_hair_l", "side_hair_r")}
        hair["ahoge"] = motion.ahoge
        pose = replace(pose,
                       head_y=pose.head_y + motion.head_y - motion.body_stretch * NECK_TO_HIP,
                       body_scale=pose.body_scale + motion.body_stretch,
                       head_roll=pose.head_roll + motion.head_roll,
                       eye_scale=quantize_eye(min(pose.eye_scale, motion.eye_scale)),
                       angles=hair)
        if affine_ok(pose):
            picture = render_affine(self.renderer, settings, pose)
        else:
            picture = self.renderer.render(settings, pose)
        image = pil_image(picture)
        x0, y0, x1, y1 = image.getchannel("A").getbbox()
        foot_x, foot_y = (round(v * self.renderer.scale) for v in self.rig.v3_foot)
        x, y = FOOT[0] + x0 - foot_x, FOOT[1] + y0 - foot_y
        if x < 0 or y < 0 or x + x1 - x0 > VIEWPORT[0] or y + y1 - y0 > VIEWPORT[1]:
            raise ValueError("人物超出预览区域")
        if self.font and y + y1 - y0 + (HERO_SIZE[1] * SCALE - VIEWPORT[1]) // 2 >= FOOTER_Y:
            raise ValueError("人物进入字幕区域")
        view = Image.new("RGBA", VIEWPORT)
        view.alpha_composite(image.crop((x0, y0, x1, y1)), (x, y))
        if motion.sparks:
            self.draw_sparks(view, motion, pose)
        if motion.dots:
            draw_thinking(view, motion.dots)
        frame = card(view, HERO_SIZE, crop=False)
        if self.font:
            draw_caption(frame, self.font, index, event, motion)
        frame = downsample(frame, HERO_SIZE)
        if self.still_tail and index / FPS >= FOCUS_REST_AT:
            self.rest_frame = frame
        return frame

    def draw_sparks(self, view: Image.Image, motion: Motion, pose) -> None:
        scale = self.renderer.scale
        foot_x, foot_y = self.rig.v3_foot
        hold_part = self.rig.parts["arms_hold"]
        hold = self.renderer.matrices(pose)["arms_hold"]
        for spark in motion.sparks:
            side = spark.side * self.spark_side
            offset_x, offset_y = SPARK_HAND_OFFSETS[side > 0]
            x, y = transform_point(hold, (hold_part["x"] + offset_x, hold_part["y"] + offset_y))
            px = FOOT[0] + round((x - foot_x + side * spark.dx) * scale)
            py = FOOT[1] + round((y - foot_y + spark.dy) * scale)
            # 方块先在更密的网格上画，描边按成片像素换算。
            supersample = 4
            size = max(1, round(spark.size * scale * supersample))
            stroke = SPARK_OUTLINE_PX * SCALE * supersample
            radius = round(SPARK_GLOW_RADIUS * scale * supersample)
            half = math.ceil((size / 2 + stroke + radius) / supersample)
            stamp = 2 * half + 1
            glow = Image.new("RGBA", (stamp * supersample, stamp * supersample))
            draw = ImageDraw.Draw(glow)
            rgb = ImageColor.getrgb(spark.color)
            edge = ImageColor.getrgb(SPARK_OUTLINE)
            left = (glow.width - size) // 2
            right = left + size - 1
            outer_left, outer_right = left - stroke, right + stroke
            draw.ellipse((outer_left - radius, outer_left - radius, outer_right + radius, outer_right + radius),
                         fill=(*rgb, round(255 * SPARK_GLOW * spark.opacity)))
            draw.rectangle((outer_left, outer_left, outer_right, outer_right),
                           fill=(*edge, round(255 * spark.opacity)))
            draw.rectangle((left, left, right, right), fill=(*rgb, round(255 * spark.opacity)))
            view.alpha_composite(glow.resize((stamp, stamp), Image.Resampling.LANCZOS), (px - half, py - half))


def indexed_frames(frames: list[Image.Image], palette: Image.Image, tolerance: int) -> list[Image.Image]:
    colors = np.asarray(palette.getpalette(), dtype=np.int16).reshape(-1, 3)
    distance = np.abs(colors[:, None] - colors[None, :]).max(axis=2)
    figure = np.s_[50:317, 145:326]  # 气泡、字幕在人物之外，逐帧保留所有颜色变化
    previous = None
    indexed = []
    for frame in frames:
        image = frame.quantize(palette=palette, dither=Image.Dither.NONE)
        pixels = np.asarray(image)
        if previous is not None and tolerance:
            # 保留与上一张已编码画面相近的颜色，让 GIF 用透明差分压缩细微色差。
            current = pixels[figure]
            last = previous[figure]
            pixels = pixels.copy()
            pixels[figure] = np.where(distance[last, current] > tolerance, current, last)
            image = Image.fromarray(pixels)
            image.putpalette(palette.getpalette())
        indexed.append(image)
        previous = pixels
    return indexed


def gif_delays(count: int) -> list[int]:
    return [(round((i + 1) * 100 / FPS) - round(i * 100 / FPS)) * 10 for i in range(count)]


def write_gif(path: Path, frames: list[Image.Image]) -> int:
    """短片共用调色板，使用 30/40 毫秒帧间隔保持 30 fps 的总时长。"""
    width, height = HERO_SIZE
    samples = frames[::7]
    atlas = Image.new("RGB", (width, height * len(samples)))
    for index, frame in enumerate(samples):
        atlas.paste(frame, (0, index * height))
    delays = gif_delays(len(frames))
    path.parent.mkdir(parents=True, exist_ok=True)
    settings = ((128, 0), (112, 14), (96, 28), (80, 42), (64, 56), (48, 66))
    with TemporaryDirectory(dir=path.parent) as directory:
        candidate = Path(directory) / path.name
        for colors, tolerance in settings:
            palette = atlas.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            encoded = indexed_frames(frames, palette, tolerance)
            encoded[0].save(candidate, save_all=True, append_images=encoded[1:], duration=delays,
                            loop=0, disposal=1, optimize=True, palette=palette.getpalette())
            size = candidate.stat().st_size
            if size <= GIF_LIMIT:
                break
        candidate.replace(path)
    return size


def write_session_gif(path: Path, frames: list[Image.Image]) -> int:
    """会话每帧重算 256 色调色板，保留颜色差异，关闭抖色。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        candidate = Path(directory) / path.name
        indexed = [frame.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
                   for frame in frames]
        indexed[0].save(candidate, save_all=True, append_images=indexed[1:],
                        duration=gif_delays(len(frames)), loop=0, disposal=1,
                        optimize=False, include_color_table=True)
        return candidate.replace(path).stat().st_size


def write_session_mp4(path: Path, frames: list[Image.Image]) -> int:
    """用本机已有的 FFmpeg 从原始 RGB 帧输出视频。"""
    ffmpeg = which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(f"{path.name} 需要 PATH 上的 FFmpeg")
    width, height = HERO_SIZE
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        candidate = Path(directory) / path.name
        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
                   "-pixel_format", "rgb24", "-video_size", f"{width}x{height}",
                   "-framerate", str(FPS), "-i", "pipe:0", "-c:v", "libx264",
                   "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(candidate)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            for frame in frames:
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("FFmpeg 无法写入会话预览")
        return candidate.replace(path).stat().st_size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clip", nargs="?", choices=(*CLIPS, "session-mp4"),
                        help="只渲染指定片段，默认渲染全部；session-mp4 只输出会话视频")
    parser.add_argument("--seed", type=int, default=42, help="调度器与 V3 动画器的随机种子")
    args = parser.parse_args(argv)

    app = media_application()
    for clip in (args.clip,) if args.clip else CLIPS:
        name = "session" if clip == "session-mp4" else clip
        motions = simulation(name, args.seed)
        print(f"正在渲染 {name} ({len(motions)} 帧)", flush=True)
        preview = Preview("right" if name == "focus-left" else "left", args.seed,
                          still_tail=name.startswith("focus"), caption=name == "session")
        frames = [preview.frame(i, motion, event) for i, (motion, event) in enumerate(motions)]
        if clip == "session-mp4":
            video = OUTPUT / "session.mp4"
            size = write_session_mp4(video, frames)
            print(f"{video.relative_to(ROOT)}  {size:,} bytes", flush=True)
            continue
        path = OUTPUT / ("screen-left/focus.gif" if name == "focus-left" else f"{name}.gif")
        size = write_session_gif(path, frames) if name == "session" else write_gif(path, frames)
        print(f"{path.relative_to(ROOT)}  {size:,} bytes", flush=True)
        if name == "session" and size > GIF_LIMIT:
            video = path.with_suffix(".mp4")
            video_size = write_session_mp4(video, frames)
            print(f"{video.relative_to(ROOT)}  {video_size:,} bytes", flush=True)
        del frames, preview
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
