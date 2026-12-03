r"""3.7 S1：``lift_motion`` 关闭时的固定输入。期望值由改动前的 master 录制，存 tests/data/v37_lift_off.json。

重录（只该在改动前的代码上做）：.venv\Scripts\python -m tests.v37_baseline
"""
import json
from dataclasses import fields
from pathlib import Path

from v3proto.animation import Animator, Pose, Settings

DATA = Path(__file__).parent / "data" / "v37_lift_off.json"
FIELDS = ("body_scale", "head_y", "eye_scale", "angles", "pinch_center", "pinch_delta", "reaction_face",
          "reaction_base", "reaction_fade", "arm_degrees", "head_roll", "root_offset", "root_roll",
          "root_pivot", "leg_degrees", "body_roll", "head_x")


def record(**settings):
    """拎起、晃晕、松手、空中再抓、松手、触摸接管、关开关：60 fps，每 4 帧记一次。"""
    a = Animator(Settings(**settings), seed=7, now=0.0, star_seed=5)
    rows = []
    for i in range(int(15 * 60)):
        t = i / 60
        if i == 30:
            a.begin_lift((325.0, 586.0), now=t, cheek=True)
        if 30 < i < 150:
            x = 100.0 * min(1.0, (i - 30) / 24)
            a.move_lift((x, -1.5 * x), x * .4, now=t)
        if 180 <= i < 270:
            x = 130.0 * (1 if (i // 14) % 2 else -1) * ((i % 14) / 14)
            a.move_lift((x, -120.0), x * .4, now=t)
        if i == 280:
            a.release_lift(now=t)
        if i == 300:
            a.begin_lift((600.0, 620.0), now=t)
        if 300 < i < 340:
            a.move_lift((2.0 * (i - 300), -80.0), float(i - 300), now=t, clamp=False)
        if i == 345:
            a.release_lift(now=t)
        if i == 360:
            a.stroke_head(12.0, now=t)
        if i == 380:
            a.release_head(now=t)
        if i == 600:
            a.begin_lift((325.0, 586.0), now=t, cheek=True)
        if i == 660:
            a.settings.lift = False
        if i == 700:
            a.settings.lift = True
        pose = a.advance(1 / 60, now=t + 1 / 60)
        if i % 4 == 0:
            rows.append([getattr(pose, n) for n in FIELDS])
    return json.loads(json.dumps(rows))


def main():
    assert set(FIELDS) | {"star_effects"} == {f.name for f in fields(Pose)}
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps({"quiet": record(breath=False, blink=False, sway=False), "full": record()},
                               separators=(",", ":")), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
