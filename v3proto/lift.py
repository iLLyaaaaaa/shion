"""Body grabbing and lift motion. Inputs use monotonic seconds, no UI clocks."""
from dataclasses import dataclass, field, replace
import math

from .motion import Spring, spring_step, pivot_matrix, translation


CLICK_SLOP = 6.0  # Qt logical pixels, independent of texture scale / DPR.
SHAKE_DISTANCE = 24.0
SHAKE_WINDOW = 2.0
SHAKE_COUNT = 3
RETURN_TIME = .90
AFTER_HOLD = .60
DIZZY_HOLD = 2.0
FADE_TIME = .35
MAX_ROLL = 8.0
SCENE_PADDING = (360, 280, 360, 100)  # Space for a foot grab tilted at either edge.
OFFSET_X = 240.0
OFFSET_Y = (-220.0, 40.0)


# 真实窗口的初值（逻辑像素，3.7 S2；打包版真机上再按手感调）
WINDOW_BIG_SPEED = 600.      # 像素/秒
WINDOW_BIG_DISTANCE = 90.    # big_window 秒内
WINDOW_TUCK_SPEED = 350.     # 向上，像素/秒
WINDOW_VELOCITY_CAP = 3000.  # 像素/秒；远在摆角被 tanh 限住之后
WINDOW_SWING_KICK = .16      # 度/秒 每 像素/秒
WINDOW_SWING_DRAG = .004     # 度 每 像素/秒
WINDOW_FAR_DISTANCE = 300.   # 摔得远


@dataclass(frozen=True)
class LiftParams:
    """3.7 拎起动作的全部参数。距离是 rig 像素，速度是 rig 像素 / 秒，角度是度。"""
    limp_face: str = 'bored'        # 放弃阶段的脸（用户选 bored；teary 备选）
    grab_time: float = .20
    struggle_time: float = 2.5      # 抓起后的挣扎
    restart_time: float = 1.5       # 放弃后又被大幅移动：再挣扎这么久
    big_speed: float = 700.
    big_distance: float = 120.      # big_window 内移动这么远也算大幅移动
    big_window: float = .25
    arm_hz: float = 5.
    arm_swing: float = 8.
    arm_phase: float = .9           # 两臂相位差（弧度）
    arm_out: float = 18.            # 脸颊横拉很大时举手的两臂往外让开的角度
    arm_out_from: float = 20.       # 横拉超过它才让（正常拎起不到 20）
    arm_out_full: float = 120.
    leg_hz: float = 3.
    leg_swing: float = 10.
    ramp: float = .12               # 挣扎幅度淡入 / 淡出
    swap_time: float = .06          # 换素材的交叉淡化
    tuck_speed: float = 500.        # 向上速度超过它就缩腿
    tuck_hold: float = .40
    # 钟摆
    swing_hz: float = 1.2
    swing_damping: float = .15
    swing_max: float = 15.
    swing_kick: float = .113        # 每 1 rig 像素/秒 的速度变化给的角速度（度/秒）
    swing_drag: float = .004        # 匀速移动时的拖后角（度 / (像素/秒)）
    velocity_tau: float = .06
    velocity_cap: float = 2200.     # 横向速度上限，滤掉一帧的跳点
    stop_grace: float = .05         # 这么久没有新位置就认为指针停了
    stop_tau: float = .10
    # 比身体晚半拍
    lag_hz: float = 1.6
    lag_damping: float = .35
    leg_lag: float = .8
    arm_lag: float = 1.
    hair_lag: float = .45
    ahoge_back: float = 4.          # 呆毛往后（负角）的上限：再大就碰到头部画布顶边被削平
    hair_max: float = 5.            # 拎起时头发 / 缎带的角度上限
    # 落地
    land_delay: float = .22         # 原型没有真实窗口：松手后这么久算碰到地面
    squash: float = 2.2             # 落地压扁的冲量（S2 由 PetWindow 负责，置 0）
    squash_hz: float = 3.5
    squash_damping: float = .35
    pout_time: float = 1.2
    far_distance: float = 150.      # 下落距离大
    dizzy_time: float = DIZZY_HOLD
    substep: float = 1/240
    # 真实窗口：落地由宿主通知（fall_lift / land_lift），下落距离是逻辑像素
    window_landing: bool = False

    def for_window(self, scale):
        """真实窗口用的参数。scale = 逻辑像素 / rig 像素。输入阈值按固定的逻辑像素定（各档身高反应相同），
        这里换成 rig 像素；Qt 逻辑坐标已除过 DPR，所以与 DPR 无关。"""
        return replace(self, window_landing=True, squash=0.,
                       big_speed=WINDOW_BIG_SPEED/scale, big_distance=WINDOW_BIG_DISTANCE/scale,
                       tuck_speed=WINDOW_TUCK_SPEED/scale, velocity_cap=WINDOW_VELOCITY_CAP/scale,
                       swing_kick=WINDOW_SWING_KICK*scale, swing_drag=WINDOW_SWING_DRAG*scale,
                       far_distance=WINDOW_FAR_DISTANCE)


@dataclass(frozen=True)
class LiftPlay:
    params: LiftParams = field(default_factory=LiftParams)
    phase: str = 'grab'
    phase_at: float = 0.
    struggle_until: float = 0.
    theta: Spring = field(default_factory=Spring)   # 未软限的摆角
    lag: Spring = field(default_factory=Spring)     # 晚半拍的摆角
    vx: float = 0.
    vy: float = 0.
    track: tuple = ()               # 最近的 (时间, x, y)
    tuck_until: float = -1e9
    tucked: bool = False
    arm: tuple = ('default', 'default', -1e9)       # (现在, 之前, 切换时刻)
    leg: tuple = ('kick', 'kick', -1e9)
    drop: float = 0.                # 松手时离地的高度
    landed_at: float | None = None
    airborne: bool = False          # 真实窗口松手后正在下落

    @property
    def far(self):
        return self.drop >= self.params.far_distance

    @property
    def roll(self):
        m = self.params.swing_max
        return m*math.tanh(self.theta.position/m)

    @property
    def lead(self):
        """腿 / 头发相对身体的角度（身体荡过去了，它们还没跟上）。"""
        m = self.params.swing_max
        return m*math.tanh(self.lag.position/m)-self.roll


def root_matrix(pose):
    return translation(*pose.root_offset) @ pivot_matrix(pose.root_pivot, pose.root_roll)


def clamp_offset(point):
    return (max(-OFFSET_X, min(OFFSET_X, point[0])),
            max(OFFSET_Y[0], min(OFFSET_Y[1], point[1])))


@dataclass
class BodyGesture:
    origin: tuple | None = None
    point: tuple = (0., 0.)
    offset: tuple = (0., 0.)
    started: bool = False

    @property
    def active(self):
        return self.origin is not None

    def press(self, logical, point, offset):
        self.origin, self.point, self.offset = tuple(logical), tuple(point), tuple(offset)
        self.started = False

    def move(self, logical):
        if not self.active:
            return False
        if math.dist(self.origin, logical) > CLICK_SLOP:
            self.started = True
        return self.started

    def clear(self):
        self.origin = None
        self.started = False


@dataclass(frozen=True)
class LiftState:
    base: str | None = None
    owns_face: bool = True
    stage: str = 'idle'
    face: str | None = None
    fade: float = 0.
    pressed_at: float = 0.
    updated_at: float = 0.
    moved_at: float = 0.
    released_at: float | None = None
    offset: tuple = (0., 0.)
    release_offset: tuple = (0., 0.)
    pivot: tuple = (543., 790.)
    velocity: float = 0.
    roll: Spring = field(default_factory=Spring)
    release_roll: Spring = field(default_factory=Spring)
    body: Spring = field(default_factory=Spring)
    arm: Spring = field(default_factory=Spring)
    head: Spring = field(default_factory=Spring)
    drop: Spring = field(default_factory=Spring)
    leg: Spring = field(default_factory=Spring)
    direction: int = 0
    extreme: float = 0.
    shakes: tuple = ()
    dizzy: bool = False
    play: LiftPlay | None = None    # 3.7 新动作；None = 原来的拎起

    @property
    def active(self):
        return self.base is not None

    @property
    def held(self):
        return self.active and self.released_at is None


def begin_lift(state, now, expression, pivot, pose):
    # Retain the old pivot on regrab: changing it while tilted would move the art.
    return LiftState(base=expression, stage='held', face='surprised',
                     pressed_at=now, updated_at=now, moved_at=now,
                     offset=pose.root_offset, pivot=state.pivot if state.active else tuple(pivot),
                     roll=state.roll if state.active else Spring(),
                     body=Spring(1-pose.body_scale), arm=Spring(pose.arm_degrees),
                     head=Spring(pose.head_roll), drop=Spring(pose.head_y-(1-pose.body_scale)*399.4),
                     leg=Spring(pose.leg_degrees))


def move_lift(state, offset, logical_x, now, clamp=True):
    """clamp=False：宿主在移动真实窗口时用，位移不受实验台的 ±240 rig 像素限制，
    否则速度（倾斜）会在限幅处变成 0。"""
    if not state.held:
        return state
    if clamp:
        offset = clamp_offset(offset)
    dt = now-state.moved_at
    velocity = state.velocity
    if dt > 1e-6:
        speed = max(-2200., min(2200., (offset[0]-state.offset[0])/dt))
        velocity += (speed-velocity)*(1-math.exp(-dt/.06))
    direction, extreme, shakes = state.direction, state.extreme, state.shakes
    if not direction:
        if abs(logical_x) >= 1e-6:
            direction, extreme = (1 if logical_x > 0 else -1), logical_x
    elif (logical_x-extreme)*direction >= 0:
        extreme = logical_x
    elif abs(logical_x-extreme) >= SHAKE_DISTANCE:
        direction, extreme = -direction, logical_x
        shakes = tuple(t for t in shakes if now-SHAKE_WINDOW <= t <= now)+(now,)
    play = state.play
    if play is not None:
        play = _move_play(play, offset, now)
    return replace(state, play=play, offset=offset, moved_at=now, velocity=velocity,
                   direction=direction, extreme=extreme, shakes=shakes,
                   dizzy=state.dizzy or len(shakes) >= SHAKE_COUNT)


def release_lift(state, now):
    if not state.held:
        return state
    state = step_lift(state, now)
    play = state.play
    if play is not None:
        play = replace(play, phase='return', phase_at=now,
                       drop=0. if play.params.window_landing else max(0., -state.offset[1]))
    return replace(state, play=play, released_at=now, stage='return',
                   release_offset=state.offset, release_roll=state.roll, velocity=0.)


def fall_lift(state):
    """真实窗口开始下落：空中举手 + 惊讶（晃晕的仍是晕脸）。"""
    play = state.play
    if play is None or state.held or play.landed_at is not None or play.airborne:
        return state
    return replace(state, play=replace(play, airborne=True))


def land_lift(state, now, distance):
    """真实窗口着地（慢放时松手即着地，distance=0）。"""
    play = state.play
    if play is None or state.held or play.landed_at is not None:
        return state
    return replace(state, play=replace(play, phase='land', phase_at=now, landed_at=now, drop=distance,
                                       tucked=False, airborne=False))


def strip_art(pose):
    """去掉整套拎起素材（抱着电脑，或素材还没读好）：手、腿、衣身都用原零件。"""
    return replace(pose, arm_art=(), leg_art=(), arm_swing=(0., 0.), leg_swing=(0., 0.))


def step_lift(state, now):
    if not state.active:
        return state
    if state.play is not None:
        return _step_play(state, now)
    dt = max(0., now-state.updated_at)
    age = max(0., now-state.pressed_at)
    if state.held:
        # Stopping the pointer decays the drive; holding still is not shaking.
        speed = state.velocity*math.exp(-max(0., now-state.moved_at)/.10)
        target = max(-MAX_ROLL, min(MAX_ROLL, -speed*.006))
        roll = spring_step(state.roll, dt, target, 3., .7)
        if abs(roll.position) > MAX_ROLL:
            roll = Spring(math.copysign(MAX_ROLL,roll.position),0.)
        offset, stage, fade = state.offset, 'held', 0.
        arm_target = 5.+2.*math.sin(age*math.tau*2.5)
        leg_target = 3.*math.sin(age*math.tau*1.7)
        face = 'dizzy' if state.dizzy else ('surprised' if age < .20 else 'teary')
    else:
        elapsed = max(0., now-state.released_at)
        # Analytic elapsed-time sampling: a stalled UI does not stretch the return.
        offset = tuple(spring_step(Spring(x), elapsed, frequency=2.4, damping=.68).position
                       for x in state.release_offset) if elapsed < RETURN_TIME else (0., 0.)
        roll = (spring_step(state.release_roll, elapsed, frequency=2.4, damping=.68)
                if elapsed < RETURN_TIME else Spring())
        hold = DIZZY_HOLD if state.dizzy else AFTER_HOLD
        if not state.owns_face and elapsed >= RETURN_TIME:
            return LiftState()
        if elapsed >= RETURN_TIME+hold+FADE_TIME:
            return LiftState()
        stage = 'return' if elapsed < RETURN_TIME else ('hold' if elapsed < RETURN_TIME+hold else 'fade')
        u = max(0., min(1., (elapsed-RETURN_TIME-hold)/FADE_TIME))
        fade = u*u*(3-2*u)
        arm_target = leg_target = 0.
        face = 'dizzy' if state.dizzy else 'teary'
    return replace(state, updated_at=now, offset=offset, roll=roll, stage=stage, face=face, fade=fade,
                   body=spring_step(state.body, dt, 0., 3., .7),
                   arm=spring_step(state.arm, dt, arm_target, 3., .7),
                   head=spring_step(state.head, dt, 0., 3., .7),
                   drop=spring_step(state.drop, dt, 0., 3., .7),
                   leg=spring_step(state.leg, dt, leg_target, 3., .7))


def start_play(state, previous, params, now):
    """给刚抓起的 state 挂上新动作；空中再抓时保留摆角和当前素材，不跳。"""
    play = LiftPlay(params=params, phase_at=now, struggle_until=now+params.grab_time+params.struggle_time,
                    track=((now, *state.offset),))
    if previous.active and previous.play is not None:
        old = previous.play
        m = params.swing_max*.999
        roll = max(-m, min(m, previous.roll.position))
        play = replace(play, theta=Spring(params.swing_max*math.atanh(roll/params.swing_max), previous.roll.velocity),
                       lag=old.lag, arm=old.arm, leg=old.leg)
    return replace(state, play=play)


def _kick(play, dv):
    return replace(play, theta=Spring(play.theta.position, play.theta.velocity+play.params.swing_kick*dv))


def _move_play(play, offset, now):
    p = play.params
    at, x, y = play.track[-1]
    dt = now-at
    if dt > 1e-6:
        mix = 1-math.exp(-dt/p.velocity_tau)
        speed = max(-p.velocity_cap, min(p.velocity_cap, (offset[0]-x)/dt))
        dv = (speed-play.vx)*mix
        vy = play.vy+((offset[1]-y)/dt-play.vy)*mix
        play = replace(_kick(play, dv), vx=play.vx+dv, vy=vy)
        if vy < -p.tuck_speed:
            play = replace(play, tucked=True, tuck_until=now+p.tuck_hold)
        track = tuple(v for v in play.track if now-v[0] <= p.big_window)+((now, *offset),)
    else:
        track = play.track[:-1]+((at, *offset),)
    far = max(math.dist(v[1:], offset) for v in track)
    play = replace(play, track=track)
    if play.phase == 'limp' and (far >= p.big_distance or math.hypot(play.vx, play.vy) >= p.big_speed):
        play = replace(play, phase='struggle', phase_at=now, struggle_until=now+p.restart_time)
    elif play.phase == 'struggle' and math.hypot(play.vx, play.vy) >= p.big_speed:
        play = replace(play, struggle_until=max(play.struggle_until, now+p.restart_time))
    return play


def _swap(current, kind, now):
    return current if current[0] == kind else (kind, current[0], now)


def art_weights(current, now, swap_time):
    """((变体, 不透明度), ...)：先把新的盖上去，再撤旧的，中间不透。"""
    kind, previous, at = current
    u = (now-at)/swap_time if swap_time > 0 else 1.
    if u >= 1 or kind == previous:
        return ((kind, 1.),)
    return ((previous, min(1., 2*(1-u))), (kind, max(0., min(1., 2*u))))


def arm_clearance(arm_swing, arm_art, pull, params):
    """举手时按脸颊横拉量 pull 把两臂绕肩往外让；其他素材不动。"""
    u = max(0., min(1., (pull-params.arm_out_from)/(params.arm_out_full-params.arm_out_from)))
    out = params.arm_out*u*dict(arm_art).get('up', 0.)
    return arm_swing[0]-out, arm_swing[1]+out


def play_pose(state):
    """这一帧的 (arm_art, leg_art, arm_swing, leg_swing)。"""
    play = state.play
    p = play.params
    now = state.updated_at
    arms = art_weights(play.arm, now, p.swap_time)
    legs = art_weights(play.leg, now, p.swap_time)
    if state.released_at is not None and play.arm[0] == 'default' and now-play.arm[2] >= p.swap_time and (
            play.leg[0] == 'kick' and state.stage == 'fade' or not state.owns_face):
        arms = legs = ()
    weight = max(0., min(1., (now-play.phase_at)/p.ramp))
    left = max(0., min(1., (play.struggle_until-now)/p.ramp))
    lead = play.lead*(1-state.fade)
    if play.phase == 'struggle':
        wave = weight*left
        t = now-state.pressed_at
        a = math.tau*p.arm_hz*t
        b = math.tau*p.leg_hz*t
        arm = (wave*p.arm_swing*math.sin(a), -wave*p.arm_swing*math.sin(a+p.arm_phase))
        leg = (wave*p.leg_swing*math.sin(b)+(1-wave)*p.leg_lag*lead,
               wave*p.leg_swing*math.sin(b+math.pi)+(1-wave)*p.leg_lag*lead)
    else:
        sway = p.arm_lag*lead if play.arm[0] == 'limp' else 0.
        arm, leg = (sway, sway), (p.leg_lag*lead, p.leg_lag*lead)
    return arms, legs, arm, leg


def _step_play(state, now):
    play = state.play
    p = play.params
    dt = max(0., now-state.updated_at)
    stage, fade, offset, roll, body = 'held', 0., state.offset, state.roll, state.body
    last = play.track[-1][0]
    steps = max(1, math.ceil(dt/p.substep-1e-9))
    h = dt/steps
    for i in range(steps):
        t = state.updated_at+h*(i+1)
        if state.held:
            if t > last+p.stop_grace and play.vx:
                vx = play.vx*math.exp(-min(h, t-last-p.stop_grace)/p.stop_tau)
                vx = 0. if abs(vx) < .5 else vx
                play = replace(_kick(play, vx-play.vx), vx=vx, vy=play.vy*math.exp(-h/p.stop_tau))
            theta = spring_step(play.theta, h, p.swing_drag*play.vx, p.swing_hz, p.swing_damping)
        else:
            theta = spring_step(play.theta, h, 0., 2.4, .68)
        play = replace(play, theta=theta)
        m = p.swing_max
        play = replace(play, lag=spring_step(play.lag, h, m*math.tanh(theta.position/m), p.lag_hz, p.lag_damping))
    if state.held:
        age = now-state.pressed_at
        if state.dizzy:
            phase = 'dizzy'
        elif age < p.grab_time:
            phase = 'grab'
        else:
            phase = 'struggle' if now < play.struggle_until else 'limp'
        if phase != play.phase:
            play = replace(play, phase=phase, phase_at=now)
        arm = {'grab': play.arm[0], 'struggle': 'up', 'limp': 'limp', 'dizzy': 'limp'}[phase]
        face = {'grab': 'surprised', 'struggle': 'angry', 'limp': p.limp_face, 'dizzy': 'dizzy'}[phase]
        if play.tucked and now >= play.tuck_until and play.vy > -p.tuck_speed:
            play = replace(play, tucked=False)
        roll = Spring(play.roll, play.theta.velocity)
    else:
        elapsed = max(0., now-state.released_at)
        if elapsed < RETURN_TIME:
            offset = tuple(spring_step(Spring(x), elapsed, frequency=2.4, damping=.68).position
                           for x in state.release_offset)
        else:
            offset = (0., 0.)
        roll = Spring(play.roll, play.theta.velocity) if elapsed < RETURN_TIME else Spring()
        if play.landed_at is None and not p.window_landing and elapsed >= p.land_delay:
            play = replace(play, landed_at=state.released_at+p.land_delay, phase='land',
                           phase_at=state.released_at+p.land_delay, tucked=False)
            body = Spring(body.position, body.velocity+p.squash)
        if play.landed_at is not None:
            offset = (offset[0], min(0., offset[1]) if state.release_offset[1] < 0 else offset[1])
        dizzy = state.dizzy or play.far
        hold = p.dizzy_time if dizzy else p.pout_time
        if not p.window_landing:
            end = max(RETURN_TIME, p.land_delay+hold)
        elif play.landed_at is None:
            end = math.inf  # 还没着地：一直等宿主通知
        else:
            end = max(RETURN_TIME, play.landed_at-state.released_at+hold)
        if not state.owns_face and elapsed >= RETURN_TIME or elapsed >= end+FADE_TIME:
            return LiftState()
        u = max(0., min(1., (elapsed-end)/FADE_TIME))
        fade = u*u*(3-2*u)
        stage = 'return' if elapsed < RETURN_TIME else ('hold' if elapsed < end else 'fade')
        if play.landed_at is None and play.airborne:
            face = 'dizzy' if state.dizzy else 'surprised'
            arm = 'up'
        elif play.landed_at is None:
            face = 'dizzy' if state.dizzy else ('surprised' if play.far else state.face)
            arm = 'up' if play.far and not state.dizzy else play.arm[0]
        else:
            face = 'dizzy' if dizzy else 'angry'
            arm = 'default'
        if not state.owns_face:
            arm = 'default'
    play = replace(play, arm=_swap(play.arm, arm, now), leg=_swap(play.leg, 'tucked' if play.tucked else 'kick', now))
    return replace(state, play=play, updated_at=now, offset=offset, roll=roll, stage=stage, face=face, fade=fade,
                   body=spring_step(body, dt, 0., *((p.squash_hz, p.squash_damping) if play.landed_at is not None
                                                    else (3., .7))),
                   arm=spring_step(state.arm, dt, 0., 3., .7),
                   head=spring_step(state.head, dt, 0., 3., .7),
                   drop=spring_step(state.drop, dt, 0., 3., .7),
                   leg=spring_step(state.leg, dt, 0., 3., .7))
