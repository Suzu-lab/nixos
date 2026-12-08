"""One function per animation state. Each takes the loop phase p in [0, 1) and returns a Pose.

The functions are pure and periodic, so the bake can sample any number of frames per row.
The tables were tuned for 6 frames per loop (Hermes' FRAMES_PER_STATE) at about 1.1 s.
"""
from __future__ import annotations

import math

from pose import Pose, pose


def pick(p: float, table):
    return table[int(p * len(table) + 1e-9) % len(table)]


def wave(p: float, cycles: int = 1) -> float:
    return math.sin(2 * math.pi * cycles * p)


def idle(p: float) -> Pose:
    """Breathing, chest settling one beat late, tail leaning side to side."""
    return pose(
        body=(0, pick(p, [0, 0, 1, 1, 1, 0])),
        chest=(0, pick(p, [0, 0, -1, 1, 0, 1])),
        sway=wave(p),
    )


HIDDEN = -8   # a front-view leg lifted this far is tucked out of sight behind the skirt


def running(p: float) -> Pose:
    """Running toward the viewer while a tool runs.

    One foot lands in front while the other is kicked back out of sight, so the feet are never
    both down (that is what reads as marching). The head leans over the landing foot, the opposite
    fist pumps forward, and the body bounces on every push.
    """
    return pose(
        body=(0, pick(p, [0, -1, 0, 0, -1, 0])),
        head=(pick(p, [-1, -1, 0, 1, 1, 0]), 1),
        ears=(0, pick(p, [0, 1, 0, 0, 1, 0])),
        leg_l=(0, pick(p, [0, 0, 0, HIDDEN, HIDDEN, -3])),
        leg_r=(0, pick(p, [HIDDEN, HIDDEN, -3, 0, 0, 0])),
        arm_l=pick(p, ["pump_down"] * 3 + ["pump_up"] * 3),
        arm_r=pick(p, ["pump_up"] * 3 + ["pump_down"] * 3),
        chest=(0, pick(p, [1, -1, 0, 1, -1, 0])),
        sway=0.5 * wave(p),
    )


# One stride in the profile view: (leg drawing, dx, dy). The far leg runs half a loop behind.
STRIDE = [("fwd", 0, 0), ("down", 0, 0), ("back", 0, 0), ("back", -1, -2), ("up", 0, 0), ("up", 2, 0)]


def running_right(p: float, mirror: str = "off", bow: str = "off") -> Pose:
    """Travelling: in profile, leaning into the run, real stride, hair and tail streaming behind."""
    near, far = pick(p, STRIDE), pick(p + 0.5, STRIDE)
    return pose(
        view="side",
        mirror=mirror,
        bow=bow,
        body=(0, pick(p, [0, 1, 0, 0, 1, 0])),
        chest=(0, pick(p, [0, -1, 1, 0, -1, 1])),
        leg_r=near[0], leg_r_at=near[1:],
        leg_l=far[0], leg_l_at=(far[1] - 1, far[2]),
        arm_r=pick(p, ["back", "mid", "fwd", "fwd", "mid", "back"]),
        arm_l=pick(p, ["fwd", "mid", "back", "back", "mid", "fwd"]),
        arm_l_at=(2, 0),
        sway=wave(p, 2),
    )


def running_left(p: float) -> Pose:
    """running-right mirrored, now showing her left side, so the bow by her left ear shows too."""
    return running_right(p, mirror="on", bow="on")


def waving(p: float) -> Pose:
    """Turn finished: one hand up, waving, eyes closed in a smile, tail wagging."""
    return pose(
        body=(0, pick(p, [0, 0, 1, 0, 0, 1])),
        chest=(0, pick(p, [0, -1, 1, 0, -1, 1])),
        arm_r=pick(p, ["raised_a", "raised_b"] * 3),
        eyes="happy",
        mouth="open",
        sway=0.6 * wave(p, 2),
    )


def jumping(p: float) -> Pose:
    """Plan complete: crouch, jump with both arms up, land. Ears pin back in the air."""
    frames = [
        pose(body=(0, 2), chest=(0, 1)),
        pose(root=(0, -2), ears=(0, 1), tail=(0, 1), chest=(0, 1),
             arm_l="raised_a", arm_r="raised_a", eyes="happy", mouth="open"),
        pose(root=(0, -3), ears=(0, 2), leg_l=(0, -1), leg_r=(0, -1), chest=(0, -1),
             arm_l="raised_a", arm_r="raised_a", eyes="happy", mouth="open",
             fx=[("sparkle_a", 3, 14), ("sparkle_b", 42, 9)]),
        pose(root=(0, -3), ears=(0, 2), leg_l=(0, -2), leg_r=(0, -2), chest=(0, -1),
             arm_l="raised_b", arm_r="raised_b", eyes="happy", mouth="open",
             fx=[("sparkle_b", 4, 10), ("sparkle_a", 41, 15)]),
        pose(root=(0, -1), tail=(0, -1), chest=(0, -1),
             arm_l="raised_a", arm_r="raised_a", eyes="happy", mouth="open"),
        pose(body=(0, 1), chest=(0, 1), eyes="happy", mouth="open"),
    ]
    return pick(p, frames)


def failed(p: float) -> Pose:
    """Something broke: slumped, ears down, slow head shake, a drop of sweat."""
    drop = pick(p, [0, 1, 2, 3, None, None])
    return pose(
        body=(0, 1),
        head=(pick(p, [0, 1, 0, -1, 0, 0]), 1),
        ears=(0, 2),
        eyes=pick(p, ["worried", "worried", "worried", "worried", "closed", "worried"]),
        mouth="frown",
        fx=[] if drop is None else [("sweat", -3, drop)],
    )


def waiting(p: float) -> Pose:
    """Blocked on Suzu: eyes wide open, looking at him, a '...' bubble, one foot tapping."""
    return pose(
        body=(0, pick(p, [0, 0, 1, 1, 1, 0])),
        chest=(0, pick(p, [0, 0, -1, 1, 0, 1])),
        leg_r=(0, pick(p, [0, -1, 0, -1, 0, -1])),
        eyes=pick(p, ["open", "open", "open", "closed", "open", "open"]),
        sway=0.4 * wave(p),
        fx=[(pick(p, ["bubble_1", "bubble_2", "bubble_3"] * 2), 0, 0)],
    )


def review(p: float) -> Pose:
    """Thinking: hand on the chin, half-closed eyes drifting away and back."""
    return pose(
        body=(0, pick(p, [0, 0, 0, 1, 1, 1])),
        chest=(0, pick(p, [0, 0, 0, -1, 1, 0])),
        arm_r="chin",
        face=(pick(p, [0, -1, -1, -1, 0, 0]), 0),
        eyes="half",
        mouth="flat",
        sway=0.5 * wave(p),
    )


STATES = {
    "idle": idle,
    "running-right": running_right,
    "running-left": running_left,
    "waving": waving,
    "jumping": jumping,
    "failed": failed,
    "waiting": waiting,
    "running": running,
    "review": review,
}
