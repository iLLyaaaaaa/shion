"""3.5 打字与道具气泡的参数（S1 GIF 原型用的就是将来运行时的值）。

S2 原样搬走：第一节进 shion/work_motion.py，第二节进 shion/work_overlay.py；
之后 tools/v35_preview.py 改为从 shion 导入，本文件删除。
"""
from __future__ import annotations

# ---- → shion/work_motion.py ------------------------------------------------------------
# 所有时间以秒计。
PROP_MIN_SHOW = 1.2                 # 气泡出现后至少停留（已定 ①）
PROP_LINGER = 1.5                   # 最后一个道具类工具结束后的续接（已定 ①）
TYPING_MIN = (1.2, 2.0)             # 每次改文件类工具开始后至少打这么久，随机（已定 ②）
KEY_PERIOD = (0.25, 0.33)           # 一次按键（抬起 + 按下）的周期，约 3～4 次/秒，每次单独抖动（S1 反馈两次：6～8、4～5.5 次/秒都太快）
KEY_UP_SHARE = (0.35, 0.55)         # 一个周期里手指抬起所占比例，每次单独抖动
KEY_PAUSE_CHANCE = 0.10             # 每次按键后停顿的概率
KEY_PAUSE = (0.2, 0.4)              # 停顿时长；停顿时是按下帧
PROP_POP = 0.15                     # 弹出：整体从 PROP_POP_FROM 缩放到 1，ease-out
PROP_POP_FROM = 0.6
PROP_FADE = 0.15                    # 收起：淡出
PROP_HOP, PROP_HOP_HEIGHT = 0.18, 3.0     # 换道具时道具小跳一下（高度为 260 基准单位）
PROP_FLOAT_PERIOD, PROP_FLOAT_AMP = 2.4, 2.0  # 超过 THINK_AFTER 的工具里道具上下浮动

TYPING_KINDS = ("edit", "write")    # hook 的工具类别（hooks/shion_hook.TOOL_KIND 的值）
PROP_OF_KIND = {"read": "book", "search": "magnifier", "bash": "terminal", "web": "telescope"}

# ---- → shion/work_overlay.py -----------------------------------------------------------
# 单位与现有三点一样：以 260 高的人物为基准，原点在头顶中心；
# x 正方向指“远离屏幕边缘”（side == "left" 时朝头左，side == "right" 时朝头右），y 向下。
BUBBLE_R = 26                       # 大气泡半径
PROP_SIZE = 32                      # 道具长边
BUBBLE_FAR = (98, 32)               # 没有花饰的一侧（side == "left"，气泡在头左）
BUBBLE_FLOWER = (60, -8)            # 花饰一侧（side == "right"，气泡在头右），抬到花饰上方
BUBBLE_FLOWER_LOW = (126, 34)       # 花饰一侧、屏幕顶部放不下时：放到花饰外侧
TAIL_FROM = {BUBBLE_FAR: (66, 52), BUBBLE_FLOWER: (30, 6), BUBBLE_FLOWER_LOW: (94, 64)}  # 小泡泡指向的头侧点
TAIL = ((5.0, 6.0), (3.5, 15.0))    # 两个小泡泡：(半径, 与大气泡边缘的间距)，沿圆心 → 头侧点排开
BUBBLE_FILL, BUBBLE_LINE, BUBBLE_LINE_WIDTH = "#FFFFFF", "#DCC8BB", 1.0
DOT_COLOR, DOT_R, DOT_STEP = "#88596B", 2.0, 11.0   # 三点沿用现有样式，横排在气泡圆心
