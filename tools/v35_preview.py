r"""3.5 S1：打字 + 道具气泡的 GIF 原型和几何自检。

.venv\Scripts\python tools\v35_preview.py [片段 ...] [--seed 42]
输出到 build/v35-s1/：typing.gif、props-left.gif、props-right.gif、long-tool.gif、mixed.gif，
以及 checks-bubble.json 和汇总的 checks.log。只消费脚本里的合成 Claude Code 事件。

调度、参数和气泡几何都来自正式模块（shion/work_motion.py、shion/work_overlay.py），
抬手帧走正式渲染器的 Settings.typing_up；气泡这里用 Pillow 画。
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hooks.shion_hook import TOOL_KIND
from shion.pet_window import MARGIN_BOTTOM, MARGIN_TOP, MARGIN_X
from shion.v3_display import V2_FOOT_GAP_RATIO, logical_scale
from shion import work_motion as W, work_overlay as O
from shion.work_motion import Motion, WorkMotion
from shion.work_overlay import circles
from tools.make_media import SCALE, media_application
from tools.work_motion_preview import (FAIL, FIGURE_HEIGHT, FPS, POST, PRE, Hook, Preview, PreviewClock,
                                       frame_times, tool, write_gif)

OUTPUT = ROOT / "build" / "v35-s1"
VIEWPORT = (360 * SCALE, 320 * SCALE)       # 比 work_motion_preview 高 10，给抬高的气泡留位置
FOOT = (VIEWPORT[0] // 2, 296 * SCALE)
CLIPS = ("typing", "props-left", "props-right", "long-tool", "mixed")
SIZES = (160, 200, 260, 320)                 # shion/controller.SIZES
SCREEN = (0, 0, 1920, 1040)                  # 自检用的可用区（x, y, w, h）
FLOWER_MARGIN = 2.0                          # 基准单位；260 高时约 2 像素，预览画布里 4 像素
# 先触发成功冷却，片段里不出点头；结束得晚一些，开头仍在专注里，不会先歪头
WARMUP = tool(-18.0, -2.0, "Bash", "warmup")
PARAMS = {W: ("PROP_MIN_SHOW", "PROP_LINGER", "TYPING_MIN", "KEY_PERIOD", "KEY_UP_SHARE", "KEY_PAUSE_CHANCE",
              "KEY_PAUSE", "PROP_POP", "PROP_POP_FROM", "PROP_FADE", "PROP_HOP", "PROP_HOP_HEIGHT",
              "PROP_FLOAT_PERIOD", "PROP_FLOAT_AMP", "TYPING_KINDS", "PROP_OF_KIND"),
          O: ("BUBBLE_R", "PROP_SIZE", "BUBBLE_FAR", "BUBBLE_FLOWER", "BUBBLE_FLOWER_LOW", "TAIL_FROM", "TAIL",
              "BUBBLE_FILL", "BUBBLE_LINE", "BUBBLE_LINE_WIDTH", "DOT_COLOR", "DOT_R", "DOT_STEP")}


# ---- 几何 -------------------------------------------------------------------------------
def flower_points(rig):
    p = rig.parts["flower"]
    alpha = np.asarray(rig.images["flower"])[..., 3]
    ys, xs = np.nonzero(alpha[::2, ::2] > 64)
    return np.stack([p["x"] + xs * 2.0, p["y"] + ys * 2.0, np.ones(len(xs))])


def flower_base(renderer, points, pose):
    """花饰像素在当前头姿下的位置（基准单位，相对静止时的头顶中心）。"""
    rig = renderer.rig
    m = renderer.matrices(pose)["flower"]
    xy = m @ points
    k = FIGURE_HEIGHT / (rig.v3_foot[1] - rig.v3_visible[1])
    return np.stack([(xy[0] - rig.v3_foot[0]) * k, (xy[1] - rig.v3_visible[1]) * k], -1)


def clearance(shapes, pts) -> float:
    """所有圆到花饰像素的最小间距（负数 = 相交）。"""
    return min(float((np.hypot(pts[:, 0] - cx, pts[:, 1] - cy) - r).min()) for cx, cy, r in shapes)


def screen_check():
    """四种人物大小、本体被 clamp_position 推到屏幕最上沿时，气泡是否在可用区里。"""
    ax, ay, aw, ah = SCREEN
    result = {}
    for size in SIZES:
        k = size / FIGURE_HEIGHT
        gap = size * V2_FOOT_GAP_RATIO
        head_top = ay - gap   # 窗口 y = 可用区顶 − MARGIN_TOP；头顶 = 窗口高 − MARGIN_BOTTOM − gap − 人物高
        assert abs((ay - MARGIN_TOP) + (size + MARGIN_TOP + MARGIN_BOTTOM) - MARGIN_BOTTOM - gap - size - head_top) < 1e-6
        for side in ("left", "right"):
            row = {}
            # 气泡在远离边缘的一侧：side == "left" 时诗音在屏幕右半边，最坏贴右边缘
            body_w = 2 * 0.5 * size  # 只用来求头顶中心的 x，取保守的半宽
            center_x = ax + aw - MARGIN_X - body_w / 2 if side == "left" else ax + MARGIN_X + body_w / 2
            choice = None
            for low in ((False, True) if side == "right" else (False,)):
                shapes = circles(side, low)
                top = min(cy - r for _, cy, r in shapes) * k + head_top
                left = min(cx - r for cx, _, r in shapes) * k + center_x
                right = max(cx + r for cx, _, r in shapes) * k + center_x
                fits = top >= ay and left >= ax and right <= ax + aw
                row.setdefault("tried", []).append({"low": low, "top_px": round(top - ay, 1),
                                                    "left_px": round(left - ax, 1), "right_px": round(ax + aw - right, 1),
                                                    "fits": fits})
                if fits and choice is None:
                    choice = "low" if low else "default"
            row["choice"] = choice
            result.setdefault(size, {})[side] = row
    return result


def sweep(renderer, points, base_pose):
    """所有可能的头姿（歪头 ±6°、头部上下 −10～22 原图像素）下，三种位置的最小间距。"""
    from dataclasses import replace
    worst = {}
    for side, low in (("left", False), ("right", False), ("right", True)):
        shapes = circles(side, low)
        best = math.inf
        for roll in range(-6, 7):
            for head_y in (-10.0, 0.0, 11.0, 22.0):
                pose = replace(base_pose, head_roll=float(roll), head_y=base_pose.head_y + head_y)
                best = min(best, clearance(shapes, flower_base(renderer, points, pose)))
        worst[f"{side}{'-low' if low else ''}"] = round(best, 2)
    return worst


# ---- 画面 -------------------------------------------------------------------------------
class V35Preview(Preview):
    def __init__(self, side: str, seed: int, motions: list[Motion], captions: list[str] | None = None):
        super().__init__(side, seed, viewport=VIEWPORT, foot=FOOT)
        self.side = side
        self.motions = motions
        self.captions = captions
        self.props = {}
        for name in W.PROP_OF_KIND.values():
            with Image.open(O.prop_path(name)) as im:
                self.props[name] = im.convert("RGBA")
        self.points = flower_points(self.rig)
        self.head = (FOOT[0], FOOT[1] - FIGURE_HEIGHT * SCALE)
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        self.small = ImageFont.truetype(str(fonts / "msyh.ttc"), 11 * SCALE)
        self.checks = {"frames": 0, "bubble_frames": 0, "flower_hits": 0, "min_clearance": math.inf,
                       "outside_view": 0, "typing_up_frames": 0}

    def frame(self, index, motion, event):
        self.settings.typing_up = motion.typing
        self.checks["typing_up_frames"] += motion.typing
        return super().frame(index, motion, event)

    def view_xy(self, bx, by):
        return self.head[0] + bx * SCALE, self.head[1] + by * SCALE

    def decorate(self, view, index, motion):
        o = self.motions[index]
        self.checks["frames"] += 1
        if self.captions:
            ImageDraw.Draw(view).text((8 * SCALE, 6 * SCALE), self.captions[index], font=self.small, fill="#594550")
        if not (o.prop or o.dots) or (o.prop and o.prop_alpha <= 0):
            return
        pop = o.prop_scale if o.prop else 1.0
        alpha = o.prop_alpha if o.prop else 1.0
        shapes = circles(self.side, False, pop)
        self.checks["bubble_frames"] += 1
        gap = clearance(shapes, flower_base(self.renderer, self.points, self.pose))
        self.checks["min_clearance"] = min(self.checks["min_clearance"], gap)
        self.checks["flower_hits"] += gap < FLOWER_MARGIN
        layer = Image.new("RGBA", view.size)
        draw = ImageDraw.Draw(layer)
        for cx, cy, r in reversed(shapes):
            x, y = self.view_xy(cx, cy)
            rr = r * SCALE
            if x - rr < 0 or y - rr < 0 or x + rr > view.width or y + rr > view.height:
                self.checks["outside_view"] += 1
            draw.ellipse((x - rr, y - rr, x + rr, y + rr), fill=O.BUBBLE_FILL, outline=O.BUBBLE_LINE,
                         width=round(O.BUBBLE_LINE_WIDTH * SCALE))
        cx, cy, _ = shapes[0]
        x, y = self.view_xy(cx, cy)
        if o.prop:
            image = self.props[o.prop]
            long_edge = O.PROP_SIZE * SCALE * pop
            k = long_edge / max(image.size)
            pic = image.resize((max(1, round(image.width * k)), max(1, round(image.height * k))),
                               Image.Resampling.LANCZOS)
            layer.alpha_composite(pic, (round(x - pic.width / 2), round(y - o.prop_hop * SCALE - pic.height / 2)))
        else:
            for i in range(o.dots):
                dx = (i - 1) * O.DOT_STEP * SCALE
                r = O.DOT_R * SCALE
                draw.ellipse((x + dx - r, y - r, x + dx + r, y + r), fill=O.DOT_COLOR)
        if alpha < 1:
            a = np.asarray(layer.getchannel("A"), np.float32) * alpha
            layer.putalpha(Image.fromarray(a.astype(np.uint8)))
        view.alpha_composite(layer)


# ---- 片段 -------------------------------------------------------------------------------
def simulate(events, times, seed, *, start=None):
    events = sorted(events, key=lambda e: e.at)
    clock = PreviewClock(min(0.0, events[0].at) if start is None else start)
    motion = WorkMotion(clock, seed=seed)
    pending = iter(events)
    event = next(pending, None)
    out = []
    for time in times:
        while event is not None and event.at <= time:
            clock.now = event.at
            motion.event(event.kind, tool_id=event.tool_id, tool=TOOL_KIND.get(event.tool, "other"))
            event = next(pending, None)
        clock.now = time
        out.append(motion.sample())
    return out


def clip(name: str, seed: int):
    """[Motion], 侧, 字幕。"""
    match name:
        case "typing":
            events = (*WARMUP, *tool(0.0, 0.9, "Edit", "e1"), *tool(1.0, 1.8, "Edit", "e2"),
                      *tool(2.0, 2.6, "Write", "w1"))
            return simulate(events, frame_times(4.4), seed), "left", None
        case "props-left" | "props-right":
            events = (*WARMUP, *tool(0.3, 0.4, "Read", "r1"), *tool(1.2, 1.5, "Grep", "g1"),
                      *tool(2.4, 4.6, "Bash", "b1"), *tool(7.2, 9.6, "WebSearch", "s1"))
            return simulate(events, frame_times(11.6), seed), name.split("-")[1], None
        case "long-tool":
            times = [18.5 + t for t in frame_times(5.0)]
            first = simulate((*tool(0.0, 24.0, "WebFetch", "f1"),), times, seed)
            second = simulate((*tool(0.0, 24.0, "Agent", "a1"),), times, seed)
            captions = ([f"联网 {t:4.1f}s：超过 20 秒后道具浮动、不出三点" for t in times]
                        + [f"子代理 {t:4.1f}s：没有道具，照旧出三点" for t in times])
            return first + second, "left", captions
        case "mixed":
            events = (*tool(0.2, 0.3, "Read", "r1"), *tool(0.9, 1.0, "Read", "r2"),
                      *tool(1.7, 2.5, "Edit", "e1"), *tool(4.2, 9.6, "Bash", "b1"))
            return simulate(events, frame_times(11.6), seed), "left", None
    raise ValueError(name)


def summary(samples):
    """片段里每段状态的起止（给日志看节奏）。"""
    rows, last = [], None
    for i, m in enumerate(samples):
        state = (m.prop or ("dots" if m.dots else "-"), "closing" if m.prop and m.prop_alpha < 1 else "", m.short or "",
                 "think" if m.thinking else "")
        if state != last:
            rows.append(f"{i / FPS:5.2f}s {' '.join(s for s in state if s)}")
            last = state
    return rows


def write_log(results: dict) -> None:
    lines = ["3.5 S1 自检", ""]
    parts = {}
    for name in ("arms", "props", "bubble"):
        path = OUTPUT / f"checks-{name}.json"
        if path.exists():
            parts[name] = json.loads(path.read_text(encoding="utf-8"))
    if "arms" in parts:
        a = parts["arms"]
        lines += ["[1] arms_hold_up 遮罩外逐像素相同",
                  f"  R 外与 arms_hold 不同的像素: {a['outside_region_diff_pixels']}（要求 0）",
                  f"  R 内不同的像素: {a['inside_region_diff_pixels']}，bbox（框内坐标）{a['diff_bbox_in_frame']}",
                  f"  原图坐标遮罩外字节相同: {a['source_outside_mask_identical']}；抬手块超出固定框的像素: {a['block_pixels_outside_frame']}",
                  f"  复现差异（原图走同一流程 vs 现有 arms_hold.png）: 共 {a['replay_diff_pixels_total']}，R 外 {a['replay_diff_pixels_outside_region']}，R 边界 {a['replay_diff_pixels_on_region_edge']}",
                  f"  R 边界一圈 {a['seam_edge_pixels']} 像素，最大通道差 {a['seam_max_channel_diff']}，P95 {a['seam_p95_channel_diff']}",
                  f"  校色: {a['color_match']}", ""]
    if "props" in parts:
        p = parts["props"]
        lines += ["[2] 道具绿边像素（G > max(R,B)+16）", f"  中线上的非背景像素: {p['content_on_midlines']}"]
        for n in ("book", "magnifier", "terminal", "telescope"):
            f = p[n]["final"]
            lines.append(f"  {n:9s} {p[n]['size']}  半透明 {f['semi_pixels']} 中偏绿 {f['semi_green']}；"
                         f"不透明边缘 {f['opaque_edge_pixels']} 中偏绿 {f['opaque_edge_green']}；不透明偏绿合计 {f['opaque_green_total']}")
        lines += ["  （终端的不透明偏绿是窗口上的绿色圆点，属于道具本身）", ""]
    if "bubble" in parts:
        b = parts["bubble"]
        lines += ["[3] 气泡不压花饰（花饰像素逐帧随头姿变换，间距单位 = 260 基准单位，要求 ≥ "
                  f"{FLOWER_MARGIN}）"]
        for name, c in b["clips"].items():
            lines.append(f"  {name:12s} 侧 {c['side']:5s} 气泡帧 {c['bubble_frames']:3d}/{c['frames']}  压花饰帧 {c['flower_hits']}  "
                         f"最小间距 {c['min_clearance']}")
        lines.append(f"  头姿全范围扫描最小间距: {b['sweep']}")
        lines += ["", "[4] 气泡不出屏"]
        for name, c in b["clips"].items():
            lines.append(f"  {name:12s} 出 GIF 画布的圆: {c['outside_view']}")
        lines.append(f"  可用区 {SCREEN[2]}×{SCREEN[3]}，人物本体推到屏幕最上沿：")
        for size, row in b["screen"].items():
            for side, r in row.items():
                tried = "；".join(f"{'低位' if t['low'] else '默认'} 顶 {t['top_px']}px 左 {t['left_px']}px 右 {t['right_px']}px "
                                 f"{'OK' if t['fits'] else '放不下'}" for t in r["tried"])
                lines.append(f"  {size:>3} {side:5s} → {r['choice']}  （{tried}）")
        lines += ["", "[参数]", f"  {b['params']}", "", "[片段节奏]"]
        for name, rows in b["timeline"].items():
            lines.append(f"  {name}: " + " | ".join(rows))
        lines += ["", "[GIF]"] + [f"  {k}  {v:,} bytes" for k, v in b["gifs"].items()]
    (OUTPUT / "checks.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clips", nargs="*", help=f"默认全部：{', '.join(CLIPS)}")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--geometry-only", action="store_true", help="只重算几何自检（改了 BUBBLE_FLOWER_LOW 这类 GIF 用不到的参数时）")
    args = parser.parse_args(argv)
    if unknown := set(args.clips) - set(CLIPS):
        parser.error(f"未知片段：{', '.join(sorted(unknown))}")
    media_application()
    path = OUTPUT / "checks-bubble.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    report.setdefault("clips", {})
    report.setdefault("timeline", {})
    report.setdefault("gifs", {})
    if args.geometry_only:   # 只重算头姿扫描和屏幕检查，不重渲 GIF
        report.pop("sweep", None)
    for name in [] if args.geometry_only else (args.clips or CLIPS):
        samples, side, captions = clip(name, args.seed)
        print(f"正在渲染 {name}（{len(samples)} 帧，side={side}）", flush=True)
        preview = V35Preview(side, args.seed, samples, captions)
        frames = [preview.frame(i, m, "") for i, m in enumerate(samples)]
        size = write_gif(OUTPUT / f"{name}.gif", frames)
        c = preview.checks
        c["min_clearance"] = round(c["min_clearance"], 2) if c["bubble_frames"] else None
        report["clips"][name] = {"side": side, **c}
        report["timeline"][name] = summary(samples)
        report["gifs"][f"build/v35-s1/{name}.gif"] = size
        print(f"  {size:,} bytes  {c}", flush=True)
        if "sweep" not in report:
            from shion.v3_display import state_pose
            report["sweep"] = sweep(preview.renderer, preview.points, state_pose("working").apply(
                preview.animator.advance(0.0)))
        del frames, preview
    if "sweep" not in report:
        from shion.v3_display import state_pose
        preview = V35Preview("right", args.seed, [Motion()])
        report["sweep"] = sweep(preview.renderer, preview.points,
                                state_pose("working").apply(preview.animator.advance(0.0)))
    report["screen"] = screen_check()
    params = {name: getattr(module, name) for module, names in PARAMS.items() for name in names}
    report["params"] = {k: ({str(a): b for a, b in v.items()} if isinstance(v, dict) else v)
                        for k, v in params.items()}
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    write_log(report)
    print((OUTPUT / "checks.log").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
