"""Two hundred basic game sounds, made from nothing but our own synthesizer (patch.py).

They are what a game can start with: every common action has a sound at once, dry, small and free of all rights but ours. Each is a list
of layers in plain numbers, so any of them can be made again, changed, or replaced later by something richer from the recipes.
"""

from __future__ import annotations

import copy
import re
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .patch import _length
from .shape import RATE

Layer = dict[str, Any]
KIND = "basic"  # the kind of a family made from one of these

# Group: what it holds, how loud its sounds are (LUFS, loudest moment, or the average of a loop), and how many versions one gets.
# A click is over before it can be loud, so its peak is what must stay low.
PEAKS = {"ui": -9.0, "motion": -9.0, "status": -6.0, "reward": -6.0, "step": -6.0, "machine": -6.0, "power": -6.0}
GROUPS: dict[str, tuple[str, float, int]] = {
    "ui": ("Buttons and menus", -25, 1), "motion": ("Panels, pages and information", -26, 1), "status": ("Success, failure and warnings", -23, 1),
    "reward": ("Rewards, items and resources", -22, 1), "step": ("Footsteps", -25, 5), "move": ("Jumping, landing and climbing", -23, 3),
    "hit": ("Things that are struck", -20, 4), "break": ("Things that break", -18, 3), "door": ("Doors, chests and locks", -21, 2),
    "melee": ("Swings, blows and blades", -19, 4), "gun": ("Firearms", -16, 4), "blast": ("Explosions and slams", -14, 3),
    "scifi": ("Lasers and energy", -18, 3), "machine": ("Motors and machines", -24, 1), "power": ("Electricity and computers", -23, 2),
    "air": ("Fire, wind and weather", -26, 1), "water": ("Water and ice", -23, 3), "magic": ("Spells and spirits", -19, 2),
    "beast": ("Creatures and voices", -19, 4), "world": ("Places, vehicles and transitions", -25, 1)}


@dataclass(frozen=True)
class Basic:
    number: int
    name: str
    group: str
    words: str
    layers: Callable[[], list[Layer]]
    seconds: float | None = None  # only for loops, and where the end matters
    loop: bool = False
    stereo: bool = False
    count: int = 0  # versions, when the group's own number does not fit
    loud: float = 0  # LUFS, when the group's own level does not fit
    more: dict[str, Any] = field(default_factory=dict)  # what is done to all of its layers together

    @property
    def versions(self) -> int:
        return self.count or (1 if self.loop else GROUPS[self.group][2])

    @property
    def level(self) -> float:
        return self.loud or GROUPS[self.group][1]


BASICS: dict[str, Basic] = {}


def basic(number: int, name: str, group: str, words: str, *layers: Layer | list[Layer], **more: Any) -> None:
    flat = [x for layer in layers for x in (layer if isinstance(layer, list) else [layer])]
    known = {k: more.pop(k) for k in ("seconds", "loop", "stereo", "count", "loud") if k in more}
    BASICS[name] = Basic(number, name, group, words, lambda: copy.deepcopy(flat), **known, more=more)


# ---------------------------------------------------------------- words for the tables below

def tone(osc: str, hz: Any, env: Any = (2, 100, 0, 30), db: float = 0, at: float = 0, **more: Any) -> Layer:
    return {"osc": osc, "hz": hz, "env": list(env), "db": db, "at": at, **more}


def noise(color: str, env: Any = (1, 60, 0, 10), db: float = 0, at: float = 0, **more: Any) -> Layer:
    return {"noise": color, "env": list(env), "db": db, "at": at, **more}


def struck(partials: list[tuple[float, float, float]], db: float = 0, at: float = 0, **more: Any) -> Layer:
    """Tones as (Hz, ms, dB) that ring after a blow."""
    return {"partials": [list(p) for p in partials], "db": db, "at": at, **more}


def clatter(low: float, high: float, ms: float, db: float = 0, at: float = 0, *, power: float = 0.35, tilt: float = 2.0, first: int = 1, layers: int = 3, **more: Any) -> list[Layer]:
    """Metal without a note. A few clear tones ring like a church bell, so here are many, at uneven distances and about equally strong, and none is heard as the pitch."""
    found, step = [], np.log(high / low) / 32
    for seed in range(first, first + layers):
        rs = np.random.RandomState(seed)
        found.append(struck([(round(low * np.exp(step * (i + rs.uniform(0, 1))), 1), round(ms * np.exp(-power * step * i) * rs.uniform(0.7, 1.2), 1),
                              round(-tilt * step * i / np.log(2) + rs.uniform(-3, 0), 1)) for i in range(32)], db, at, **more))
    return found


def bed(color: str, db: float = 0, **more: Any) -> Layer:
    """Noise that goes on for as long as the sound."""
    return {"noise": color, "db": db, "at": 0, **more}


def hum(osc: str, hz: Any, db: float = 0, **more: Any) -> Layer:
    return {"osc": osc, "hz": hz, "db": db, "at": 0, **more}


def fall(begin: float, end: float, ms: float) -> list[list[float]]:
    """A quick drop that slows down, as in every skin, body and drum."""
    return [[0, begin], [ms * 0.35, end + (begin - end) * 0.35], [ms, end]]


def move(*points: tuple[float, float]) -> list[list[float]]:
    return [list(p) for p in points]


def snap(db: float = -8, ms: float = 5, hp: float = 2500, at: float = 0) -> Layer:
    return noise("white", (0.1, ms, 0, 2), db, at, hp=hp)


def thud(begin: float, end: float, ms: float, decay: float, db: float = 0, at: float = 0, **more: Any) -> Layer:
    """Weight. The drive gives it overtones, so that small speakers can say it too."""
    return tone("sine", fall(begin, end, ms), (0.6, decay, 0, 10), db, at, **{"drive": 0.25, **more})


def grains(source: Layer, count: int, over: float, **how: Any) -> Layer:
    return {**source, "grains": {"count": count, "over": over, **how}}


def again(source: Layer, *times: tuple[float, float, float]) -> Layer:
    return {**source, "repeat": [list(t) for t in times]}


# ---------------------------------------------------------------- 1 to 40: menus, information and rewards

basic(1, "soft_button_click", "ui", "ui button click soft press", tone("triangle", 700, (1, 25, 0, 8)), noise("white", (0.2, 6, 0, 2), -18, hp=3000))
basic(2, "hard_button_click", "ui", "ui button click hard press", tone("square", 1200, (0.5, 12, 0, 5), drive=0.15, lp=5200), noise("white", (0.2, 8, 0, 2), -5, bp=2500, q=1.2))
basic(3, "wooden_tick", "ui", "ui tick wood wooden select", tone("sine", 900, (0.4, 25, 0, 5)), noise("white", (0.2, 25, 0, 4), -6, bp=1500, q=1.5, lp=3000))
basic(4, "glass_tick", "ui", "ui tick glass select", struck([(2100, 70, 0), (3370, 35, -7)]), snap(-22, 3, 5000))
basic(5, "menu_hover", "ui", "ui menu hover focus highlight", tone("sine", move((0, 1100), (25, 1400)), (4, 40, 0, 8)))
basic(6, "menu_select", "ui", "ui menu select choose confirm", tone("triangle", move((0, 650), (60, 950)), (1, 90, 0, 20)), snap(-20, 4))
basic(7, "menu_back", "ui", "ui menu back cancel close", tone("triangle", move((0, 800), (80, 430)), (1, 100, 0, 20), lp=2600))
basic(8, "toggle_on", "ui", "ui toggle switch on enable", tone("sine", 550, (1.5, 45, 0, 10), -2), tone("sine", 850, (1.5, 60, 0, 10), 0, 45))
basic(9, "toggle_off", "ui", "ui toggle switch off disable", tone("sine", 850, (1.5, 45, 0, 10)), tone("sine", 550, (1.5, 60, 0, 10), -2, 45))
basic(10, "slider_tick", "ui", "ui slider step move value", tone("triangle", 900, (0.6, 12, 0, 4)), snap(-24, 3), count=5)

basic(11, "panel_open", "motion", "ui panel window open slide", noise("pink", (0, 1, 1, 1), bp=move((0, 450), (180, 2000)), q=1.3, swell=move((0, 0), (40, 1), (120, .7), (190, 0))))
basic(12, "panel_close", "motion", "ui panel window close slide", noise("pink", (0, 1, 1, 1), bp=move((0, 2000), (140, 350)), q=1.3, swell=move((0, 0), (15, 1), (100, .6), (145, 0))), tone("sine", 500, (1, 35, 0, 6), -9, 128))
basic(13, "page_turn", "motion", "ui page paper book turn", noise("pink", (12, 55, 0, 10), -3, bp=1300, q=1.1, uneven=[7, 10]), noise("white", (18, 80, 0, 10), 0, 52, bp=move((0, 1800), (80, 3000)), q=1, uneven=[6, 12]), noise("white", (5, 45, 0, 10), -4, 122, bp=2300, q=1.2), count=4)
basic(14, "tab_change", "motion", "ui tab change switch", tone("triangle", 1000, (0.8, 25, 0, 5)), tone("triangle", 1400, (0.8, 22, 0, 5), -7, 20))
basic(15, "text_tick", "motion", "ui text type letter dialogue reveal", noise("white", (0.4, 8, 0, 2), bp=2000, q=2.2), tone("triangle", 620, (0.4, 7, 0, 2), -10), count=6)
basic(16, "scroll_wheel", "motion", "ui scroll wheel list", noise("white", (0.3, 12, 0, 3), bp=1800, q=1.6), tone("triangle", 400, (0.6, 14, 0, 4), -12), count=5)
basic(17, "tooltip", "motion", "ui tooltip hint appear", tone("sine", 1600, (12, 80, 0, 15)), tone("sine", 3200, (12, 60, 0, 15), -20))
basic(18, "drag_pickup", "motion", "ui drag pick lift grab", tone("triangle", move((0, 350), (60, 600)), (2, 85, 0, 15)), noise("white", (0.2, 10, 0, 2), -12, hp=1800))
basic(19, "drop_into_slot", "motion", "ui drop slot place inventory", tone("sine", fall(450, 220, 35), (0.6, 70, 0, 10), drive=0.1), snap(-17, 4, 3000))
basic(20, "loading_pulse", "motion", "ui loading wait busy pulse", hum("triangle", 500, lp=move((0, 700), (300, 2400), (1000, 700), (2000, 700)), swell=move((0, 0), (20, 1), (140, .35), (420, 0), (2000, 0))), loop=True, seconds=2.0)

basic(21, "accepted", "status", "success accept ok confirm yes", tone("sine", 700, (4, 130, 0, 30)), tone("sine", 1400, (4, 130, 0, 30), -4, 25))
basic(22, "denied", "status", "fail denied no refuse wrong", again(tone("square", 170, (2, 1, 1, 8), hold=58, lp=900), (0, 0, 1), (110, 0, 1)))
basic(23, "invalid_target", "status", "fail invalid target cannot", tone("triangle", move((0, 500), (70, 260)), (1, 95, 0, 15)), noise("white", (0.5, 45, 0, 8), -13, bp=1000, q=1.4))
basic(24, "error_alert", "status", "fail error alert problem", again(tone("pulse", 240, (3, 1, 1, 10), hold=70, width=0.3, lp=1800, drive=0.08), (0, 0, 1), (135, 0, 1), (270, 0, 1)))
basic(25, "warning_loop", "status", "warning alarm caution two tones", again(tone("sine", 650, (10, 1, 1, 14), hold=150), *[(i * 180, 0, 850 / 650 if i % 2 else 1) for i in range(6)]), loop=True, seconds=1.08)
basic(26, "critical_warning_loop", "status", "warning alarm critical danger urgent", hum("triangle", 900, am=[7, 0.9]), hum("pulse", 150, -13, width=0.4, lp=1500, am=[7, 0.6]), loop=True, seconds=2.0)
basic(27, "objective_update", "status", "objective quest update mission", tone("sine", 900, (10, 300, 0, 60)), tone("sine", 1800, (10, 220, 0, 50), -9), noise("white", (0, 1, 1, 1), -24, bp=move((0, 2500), (200, 6000)), swell=move((0, 0), (120, 1), (260, 0))))
basic(28, "checkpoint", "status", "checkpoint reached milestone", tone("triangle", 450, (3, 420, 0, 60), lp=3200), tone("sine", 900, (100, 380, 0, 60), -3), tone("sine", 1350, (140, 320, 0, 60), -13))
basic(29, "save_complete", "status", "save saved complete done", tone("triangle", 300, (2, 80, 0, 15)), tone("sine", 1200, (4, 180, 0, 40), -5, 30))
basic(30, "connection_lost", "status", "connection lost disconnect network", tone("pulse", move((0, 600), (350, 120)), (3, 1, 1, 20), width=0.35, hold=330, lp=3200, swell=move((0, 1), (88, 1), (92, .1), (110, .1), (114, 1), (190, 1), (193, .05), (222, .05), (226, .9), (290, .8), (293, .1), (312, .1), (315, .7), (380, 0))), again(noise("white", (1, 1, 1, 4), -12, hold=16, bp=1800), (90, 0, 1), (192, -2, 1), (292, -4, 1)))

_COIN = [(2400, 170, 0), (3900, 100, -4), (5300, 60, -8)]
basic(31, "coin_pickup", "reward", "coin money gold pickup collect", struck(_COIN), snap(-20, 2, 5000), count=4)
basic(32, "coins", "reward", "coins currency money gold bundle many", again(struck(_COIN), (0, 0, 1), (48, -2, 1.03), (95, -3, .98), (150, -5, 1.05), (218, -7, .96)), snap(-20, 2, 5000), count=3)
basic(33, "item_pickup", "reward", "item pickup collect take", tone("triangle", move((0, 400), (100, 1000)), (1, 160, 0, 30)), snap(-14, 6))
basic(34, "heavy_item_pickup", "reward", "item pickup heavy take", tone("sine", move((0, 160), (90, 192)), (2, 180, 0, 30), drive=0.3), tone("triangle", move((0, 480), (90, 576)), (2, 150, 0, 30), -7), noise("brown", (0.5, 40, 0, 8), -10, lp=1400))
basic(35, "rare_item", "reward", "item rare legendary reveal loot", struck([(800, 520, 0)]), struck([(1600, 460, -3)], -2, 35), struck([(2700, 380, -6)], -4, 70), noise("white", (0, 1, 1, 1), -21, hp=5000, wide=0.6, swell=move((0, 0), (260, 1), (420, 0))), stereo=True)
basic(36, "health_pickup", "reward", "health heal potion pickup", tone("triangle", move((0, 500), (180, 750)), (12, 330, 0, 60), lp=2400, wide=0), tone("triangle", move((0, 503), (180, 756)), (12, 330, 0, 60), -5, lp=2400), tone("sine", move((0, 1000), (180, 1500)), (40, 260, 0, 60), -13))
basic(37, "ammo_pickup", "reward", "ammo ammunition magazine pickup", again(struck([(1500, 22, 0), (2700, 15, -4)]), (0, 0, 1), (42, -2, 1.08), (90, -1, .94)), snap(-10, 3), thud(260, 200, 20, 60, -3, 128))
basic(38, "resource_depleted", "reward", "resource empty depleted out", tone("saw", move((0, 300), (200, 90)), (3, 230, 0, 30), lp=move((0, 1500), (200, 250)), drive=0.1))
basic(39, "inventory_full", "reward", "inventory full no room", again(tone("square", 220, (2, 1, 1, 6), hold=48, lp=1200), (0, 0, 1), (90, 0, 1)), tone("square", 220, (2, 1, 1, 5), -2, 180, hold=22, lp=1200))
basic(40, "item_equipped", "reward", "item equip wear weapon ready", snap(-9, 6, 1800), tone("sine", fall(240, 180, 20), (0.6, 60, 0, 8), drive=0.2), struck([(1800, 90, 0), (2950, 55, -6)], -13, 45))

# ---------------------------------------------------------------- 41 to 60: feet and bodies

basic(41, "step_concrete", "step", "footstep step concrete stone street", noise("pink", (0.3, 65, 0, 8), bp=900, q=0.8), thud(150, 90, 30, 45, -5), snap(-15, 4, 2200), noise("pink", (4, 35, 0, 8), -12, 62, bp=1700, q=1))
basic(42, "step_wood", "step", "footstep step wood floor boards", tone("triangle", fall(205, 180, 15), (0.4, 90, 0, 10), drive=0.15), tone("triangle", 430, (0.4, 45, 0, 8), -6), noise("pink", (0.2, 15, 0, 3), -5, bp=1500, q=0.7), noise("pink", (3, 28, 0, 6), -14, 70, bp=1100))
basic(43, "step_metal", "step", "footstep step metal grate stairs", struck([(420, 140, 0), (970, 90, -3), (1730, 50, -6), (2610, 34, -9)], -3), noise("pink", (0.2, 26, 0, 4), 0, bp=1400, q=0.6), thud(170, 110, 20, 40, -5))
basic(44, "step_gravel", "step", "footstep step gravel stones", grains(noise("white", (0.2, 9, 0, 2), bp=2300, q=1.5), 14, 105, low=.45, high=2.1, spread=12), grains(noise("white", (0.2, 6, 0, 2), -7, 45, hp=3000), 10, 80, spread=14), thud(150, 105, 25, 50, -8))
basic(45, "step_dirt", "step", "footstep step dirt earth ground", noise("brown", (0.8, 80, 0, 10), lp=1200, hp=90), thud(130, 90, 25, 60, -7), grains(noise("white", (0.2, 5, 0, 2), -15, bp=2400), 8, 90, spread=12))
basic(46, "step_grass", "step", "footstep step grass leaves", noise("pink", (9, 55, 0, 10), bp=2500, q=0.8, uneven=[8, 8]), noise("pink", (14, 60, 0, 12), -3, 48, bp=3000, q=0.8, uneven=[6, 10]), thud(120, 85, 25, 50, -7))
basic(47, "step_snow", "step", "footstep step snow crunch", grains(noise("white", (0.3, 6, 0, 2), bp=1800, q=1.4, drive=0.2), 60, 150, low=.6, high=1.7, spread=9), noise("pink", (12, 110, 0, 15), -9, bp=1100, q=0.8), thud(110, 80, 25, 50, -10))
basic(48, "step_water", "step", "footstep step water puddle shallow splash", noise("pink", (6, 170, 0, 20), bp=move((0, 700), (70, 2500), (180, 500)), q=1.5), grains(tone("sine", move((0, 700), (40, 1300)), (1, 35, 0, 5), -9, 40), 7, 130, low=.6, high=2, spread=12), thud(130, 85, 30, 60, -7))
basic(49, "step_mud", "step", "footstep step mud swamp wet", noise("brown", (1.5, 90, 0, 10), lp=900, drive=0.2), noise("pink", (18, 120, 0, 15), -3, 40, bp=move((0, 250), (140, 650)), q=4, drive=0.25), grains(tone("sine", move((0, 320), (35, 620)), (1, 30, 0, 5), -13, 70), 5, 90, low=.7, high=1.7))
basic(50, "step_carpet", "step", "footstep step carpet soft indoors", noise("brown", (1.5, 45, 0, 8), lp=650, hp=80), tone("sine", 85, (1, 40, 0, 8), -9, drive=0.2), noise("pink", (6, 40, 0, 8), -17, 25, bp=1800))

basic(51, "jump", "move", "jump takeoff leap hop", noise("pink", (0, 1, 1, 1), 0, bp=move((0, 750), (150, 2700), (210, 3000)), q=1.2, swell=move((0, .15), (55, 1), (130, .5), (210, 0))), tone("sine", move((0, 330), (60, 430), (160, 620)), (18, 150, 0, 20), -9), noise("pink", (.5, 18, 0, 4), -10, bp=1500, q=.8))
basic(52, "land_light", "move", "land landing light jump", thud(140, 70, 35, 60), noise("pink", (0.4, 80, 0, 10), -4, bp=900, q=0.7), again(noise("white", (0.3, 8, 0, 2), -14, bp=2200), (0, 0, 1), (38, -4, 1.2)))
basic(53, "land_heavy", "move", "land landing heavy fall ground", thud(100, 40, 70, 190, drive=0.5), noise("brown", (0.5, 250, 0, 25), -3, lp=1500), noise("pink", (0.3, 45, 0, 6), -5, bp=1500, q=0.8), grains(noise("white", (0.2, 7, 0, 2), -17, 40, bp=2600), 14, 230, fade=12))
basic(54, "body_roll", "move", "roll dodge tumble body", again(noise("brown", (3, 85, 0, 15), lp=900), (0, 0, 1), (130, -2, .9), (265, -3, 1.1)), noise("pink", (30, 1, 1, 60), -8, hold=280, bp=1600, q=0.9, uneven=[45, 14]), again(thud(110, 70, 30, 60, -4), (0, 0, 1), (132, -2, 1), (268, -4, 1)))
basic(55, "slide_loop", "move", "slide sliding skid friction ground", bed("pink", bp=1200, q=0.9, flow=[180, .35], uneven=[60, 7]), bed("white", -13, bp=3800, uneven=[35, 12]), bed("brown", -9, lp=500), loop=True, seconds=2.0)
basic(56, "ladder_climb", "move", "ladder climb rung", tone("triangle", 200, (0.5, 60, 0, 8), drive=0.15), struck([(640, 110, 0), (1480, 80, -4), (2350, 45, -8)], -9), noise("white", (8, 45, 0, 10), -12, 70, bp=2000, q=1.3), count=4)
basic(57, "cloth_move", "move", "cloth clothes fabric rustle", noise("pink", (20, 100, 0, 20), bp=2200, q=0.7, flow=[25, .5], uneven=[14, 12]), noise("pink", (15, 70, 0, 20), -7, 62, bp=1300, q=0.8, uneven=[11, 12]), count=5)
basic(58, "leather_creak", "move", "leather creak strap saddle", tone("saw", move((0, 88), (70, 112), (120, 94), (180, 106)), (25, 1, 1, 40), hold=130, bp=600, q=5, uneven=[13, 16], drift=[20, 1.5]), noise("pink", (25, 130, 0, 25), -14, bp=1500, uneven=[12, 14]))
basic(59, "gear_rattle", "move", "gear equipment rattle keys belt", grains(struck([(1700, 38, 0), (2630, 26, -3), (3900, 16, -6)]), 9, 200, low=.7, high=1.35, spread=12), noise("pink", (15, 120, 0, 20), -15, bp=2000, uneven=[14, 12]), count=5)
basic(60, "swim_stroke", "move", "swim stroke water paddle", noise("pink", (0, 1, 1, 1), bp=move((0, 280), (200, 520), (450, 330)), q=1.6, swell=move((0, 0), (190, 1), (460, 0)), uneven=[40, 6]), noise("pink", (0, 1, 1, 1), -5, bp=move((0, 900), (220, 1800), (450, 1100)), q=1.6, swell=move((0, 0), (210, 1), (460, 0)), uneven=[28, 9]), grains(tone("sine", move((0, 500), (45, 900)), (1, 40, 0, 5), -13, 120), 8, 300, low=.6, high=1.9))

# ---------------------------------------------------------------- 61 to 80: matter

basic(61, "wood_knock", "hit", "impact hit wood knock small", struck([(320, 95, 0), (740, 42, -4), (1390, 22, -10)]), noise("pink", (0.1, 5, 0, 2), -5, lp=2600))
basic(62, "wood_impact", "hit", "impact hit wood large log beam", struck([(95, 240, 0), (210, 150, -2), (470, 80, -5), (880, 40, -10)], 0, drive=0.3), noise("pink", (0.1, 22, 0, 4), -4, lp=5000), noise("brown", (1, 90, 0, 10), -9, bp=420, q=1))
basic(63, "stone_impact", "hit", "impact hit stone rock", noise("pink", (0.1, 60, 0, 8), bp=1000, q=0.9), tone("sine", fall(230, 180, 12), (0.4, 50, 0, 8), -5, drive=0.2), snap(-9, 5, 2800), grains(noise("white", (0.1, 5, 0, 2), -17, 30, bp=2800), 8, 110, fade=8))
basic(64, "ceramic_impact", "hit", "impact hit ceramic pot plate", struck([(1100, 240, 0), (2300, 150, -3), (3800, 80, -7), (1720, 120, -8)]), snap(-9, 4, 3500), noise("pink", (0.2, 25, 0, 4), -9, bp=900))
basic(65, "glass_impact", "hit", "impact hit glass bottle", struck([(2700, 330, 0), (4100, 270, -5), (6800, 160, -3), (3320, 180, -10)]), snap(-7, 4, 5000))
basic(66, "metal_clang", "hit", "impact hit metal clang pipe", clatter(500, 10000, 300, power=.5, tilt=1.2), noise("white", (.1, 40, 0, 6), -1, bp=2600, q=.5, drive=.3), noise("pink", (3, 160, 0, 20), -11, bp=3200, q=.8, uneven=[12, 12]))
basic(67, "rubber_bounce", "hit", "impact bounce rubber ball", again(tone("sine", fall(320, 150, 60), (0.8, 75, 0, 8), drive=0.2), (0, 0, 1), (260, -6, 1.06), (440, -12, 1.12)), again(noise("pink", (0.3, 10, 0, 2), -9, lp=2500), (0, 0, 1), (260, -7, 1), (440, -14, 1)))
basic(68, "plastic_knock", "hit", "impact hit plastic toy", tone("triangle", 650, (0.3, 35, 0, 5)), noise("white", (0.2, 35, 0, 5), -4, bp=1800, q=1.5), hp=300)
basic(69, "flesh_impact", "hit", "impact hit flesh body meat", noise("pink", (.2, 30, 0, 5), 0, bp=1100, q=.7, drive=.4), thud(150, 60, 40, 100, -1, drive=.5), noise("pink", (5, 90, 0, 12), -3, 12, bp=move((0, 700), (35, 2300), (95, 900)), q=2.2, uneven=[8, 14]), grains(noise("white", (.3, 7, 0, 2), -7, 30, bp=2100, q=1.8), 26, 330, low=.5, high=1.8, thin=1.5, fade=14), grains(tone("sine", move((0, 600), (18, 1300)), (.5, 14, 0, 3), -9, 50), 12, 330, low=.6, high=1.8, thin=1.4, fade=12))
basic(70, "dirt_impact", "hit", "impact hit dirt earth ground", noise("brown", (0.4, 95, 0, 12), lp=1300), thud(130, 75, 30, 65, -3), grains(noise("white", (0.2, 7, 0, 2), -9, bp=2300, q=1), 22, 125, low=.5, high=2, spread=14, fade=8))

basic(71, "wood_snap", "break", "break wood snap branch crack", noise("white", (0.1, 16, 0, 3), 0, 0, bp=700, q=1.3, drive=0.3), noise("white", (0.1, 13, 0, 3), -1, 17, bp=1800, q=1.4), noise("white", (0.1, 18, 0, 3), -2, 41, bp=3000, q=1.2), struck([(190, 110, 0), (420, 60, -4)], -5))
basic(72, "crate_break", "break", "break crate box wood smash barrel", struck([(110, 220, 0), (240, 140, -2), (520, 80, -5)], -1, drive=0.4), noise("pink", (0.1, 60, 0, 8), -3, lp=5000), grains(noise("white", (0.1, 15, 0, 3), -2, 12, bp=1500, q=1.4, drive=0.3), 9, 250, low=.5, high=2, spread=8), grains(struck([(430, 45, 0), (980, 26, -4)], -11, 190), 14, 430, low=.6, high=1.8, thin=1.4, fade=12))
basic(73, "glass_break", "break", "break glass window shatter", noise("white", (0.1, 45, 0, 6), hp=2500, drive=0.2), grains(struck([(3400, 90, 0), (5100, 55, -4), (7300, 35, -7)], -3, 8), 30, 700, low=.65, high=1.6, thin=1.7, fade=14, spread=10), grains(noise("white", (0.1, 9, 0, 2), -9, 5, hp=4000), 40, 500, thin=1.8, fade=14), noise("pink", (0.2, 35, 0, 5), -7, bp=900))
basic(74, "ceramic_shatter", "break", "break ceramic pot vase plate shatter", struck([(900, 90, 0), (1500, 60, -4)]), snap(-4, 14, 1800), grains(struck([(2300, 75, 0), (3700, 45, -4)], -4, 10), 20, 400, low=.65, high=2, thin=1.6, fade=13), noise("pink", (0.2, 40, 0, 6), -6, bp=1100))
basic(75, "metal_buckle", "break", "break metal bend buckle groan", clatter(280, 5500, 140, drive=.2), noise("pink", (.1, 50, 0, 7), 2, bp=900, q=.5, drive=.4), thud(160, 75, 35, 90, -2, drive=.5), grains(clatter(700, 7000, 40, -5, 50, first=9, layers=1)[0], 18, 240, low=.7, high=1.4, fade=10), grains(noise("pink", (.2, 14, 0, 3), -5, 50, bp=1700, q=.7), 14, 240, fade=10))
basic(76, "cable_snap", "break", "break cable rope wire snap", noise("white", (0.1, 14, 0, 3), bp=2000, q=1, drive=0.4), tone("triangle", fall(700, 100, 100), (0.5, 130, 0, 15), -3, drive=0.2), struck([(1330, 210, 0), (2870, 140, -4), (4210, 80, -8)], -15, 5))
basic(77, "rock_crumble", "break", "break rock stone crumble cave rubble", grains(noise("brown", (1, 75, 0, 10), bp=380, q=0.8, drive=0.3), 7, 420, low=.6, high=1.7, spread=6), grains(noise("pink", (0.3, 28, 0, 4), -4, bp=1100, q=1), 16, 600, low=.6, high=1.8, thin=1.2, fade=8), grains(noise("white", (0.1, 7, 0, 2), -11, 120, bp=2600, q=1.2), 45, 800, low=.5, high=1.8, thin=1.4, fade=14))
basic(78, "ice_crack", "break", "break ice crack frozen", again(noise("white", (0.1, 11, 0, 2), hp=2200, drive=0.2), (0, 0, 1), (64, -5, 1), (97, -2, 1), (238, -7, 1)), again(struck([(1800, 240, 0), (3100, 200, -4), (4630, 120, -9)], -5), (0, 0, 1), (97, -3, 1.13), (238, -6, .91)), thud(210, 120, 20, 50, -7))
basic(79, "debris_settle", "break", "debris settle falling rubble bits", grains(noise("white", (0.1, 10, 0, 2), bp=1700, q=1.5), 26, 1500, low=.5, high=2, thin=2, fade=16), grains(struck([(520, 50, 0), (1240, 28, -4)], -3), 16, 1400, low=.5, high=2.1, thin=1.9, fade=14), loud=-21)
basic(80, "collapse", "break", "collapse building break large fall", noise("brown", (0, 1, 1, 1), -4, lp=700, swell=move((0, 0), (450, .6), (520, 1), (1400, .45), (2900, 0)), uneven=[70, 9]), thud(85, 34, 120, 600, 0, 500, drive=0.6), noise("pink", (0.3, 260, 0, 30), -4, 500, lp=4500), grains(noise("white", (0.1, 18, 0, 3), -6, 260, bp=1300, q=1.4, drive=0.3), 26, 1100, low=.5, high=2.1), tone("saw", move((0, 62), (500, 47), (1100, 70), (1500, 41)), (120, 1, 1, 300), -14, 380, hold=1000, formants=[[340, 8, 0], [820, 9, -4]], uneven=[45, 16], drift=[90, 2.5]), grains(noise("white", (0.1, 9, 0, 2), -11, 800, bp=1900, q=1.2), 60, 2200, low=.5, high=2, thin=1.6, fade=16), count=2, loud=-15)

# ---------------------------------------------------------------- 81 to 110: mechanisms, blows and firearms

basic(81, "door_latch", "door", "door latch handle click", noise("white", (0.1, 9, 0, 2), bp=2000, q=1.6), tone("triangle", 400, (0.4, 28, 0, 5), -3, 46), snap(-13, 4, 2000, 46), tone("triangle", 1200, (0.3, 14, 0, 3), -9, 88))
basic(82, "wood_door_open", "door", "door wood wooden open creak", again(noise("white", (0.1, 9, 0, 2), -5, bp=1900, q=1.6), (0, 0, 1), (42, -4, .7)), tone("saw", move((0, 82), (200, 97), (420, 76), (700, 104)), (60, 1, 1, 140), -1, 90, hold=560, formants=[[move((0, 380), (350, 560), (700, 430)), 6, 0], [1250, 7, -7]], uneven=[21, 20], drift=[70, 2]), noise("pink", (80, 1, 1, 160), -15, 80, hold=480, bp=900, uneven=[50, 10]))
basic(83, "wood_door_close", "door", "door wood wooden close shut slam", struck([(140, 260, 0), (330, 150, -3), (610, 80, -8)], drive=0.35), noise("pink", (0.2, 40, 0, 6), -3, lp=3500), thud(120, 70, 30, 110, -3), noise("white", (0.1, 9, 0, 2), -8, 35, bp=2100, q=1.6))
basic(84, "metal_door_close", "door", "door metal close shut slam", thud(130, 90, 25, 160, drive=0.5), struck([(260, 720, 0), (610, 560, -3), (1300, 330, -6), (2140, 180, -10)], -4, drive=0.15), noise("pink", (0.1, 45, 0, 6), -3, lp=5000), noise("white", (0.1, 12, 0, 2), -9, 62, bp=1800, q=1.5))
basic(85, "sliding_door", "door", "door sliding slide open", noise("pink", (0, 1, 1, 1), bp=move((0, 600), (480, 1500)), q=1.1, swell=move((0, 0), (50, 1), (440, .8), (500, 0)), uneven=[30, 6]), noise("brown", (0, 1, 1, 1), -7, lp=400, swell=move((0, 0), (50, 1), (440, .8), (500, 0))), thud(190, 120, 20, 70, 0, 486), noise("pink", (0.2, 22, 0, 4), -5, 486, bp=900))
basic(86, "future_door", "door", "door scifi futuristic space open", tone("sine", move((0, 100), (420, 220)), (25, 1, 1, 40), hold=380, drive=0.45, lp=1600), noise("pink", (0, 1, 1, 1), -4, bp=move((0, 700), (420, 2600)), q=1.3, swell=move((0, 0), (70, 1), (380, .7), (440, 0))), tone("sine", 500, (0.5, 45, 0, 8), -5, 440), snap(-10, 5, 2200, 440))
basic(87, "drawer_open", "door", "drawer open cupboard desk", noise("pink", (0, 1, 1, 1), bp=900, q=1.2, uneven=[22, 13], swell=move((0, 0), (40, 1), (270, .7), (300, 0))), struck([(290, 85, 0), (680, 42, -4)], 0, 296), noise("pink", (0.1, 8, 0, 2), -5, 296, lp=3000))
basic(88, "chest_open", "door", "chest open treasure lid", again(noise("white", (0.1, 9, 0, 2), -3, bp=1900, q=1.6), (0, 0, 1), (38, -5, .75)), tone("saw", move((0, 68), (160, 86), (270, 72)), (30, 1, 1, 60), -4, 95, hold=190, formants=[[430, 6, 0], [1080, 7, -7]], uneven=[17, 18], drift=[50, 2]), struck([(180, 190, 0), (390, 100, -4)], -1, 390, drive=0.25), noise("pink", (0.2, 25, 0, 4), -7, 390, lp=2600))
basic(89, "mechanical_lock", "door", "lock unlock key mechanism", again(struck([(2100, 26, 0), (3400, 16, -4)]), (0, 0, 1), (52, -2, .92), (106, -1, 1.1), (166, -3, .85)), again(snap(-6, 4, 2500), (0, 0, 1), (52, -2, 1), (106, -1, 1), (166, -3, 1)), struck([(250, 120, 0), (590, 70, -4), (1240, 40, -8)], 0, 226, drive=0.25), noise("pink", (0.1, 14, 0, 3), -5, 226, lp=3500))
basic(90, "pressure_hatch", "door", "hatch airlock pressure steam open", noise("white", (4, 500, 0, 40), hp=2400), struck([(170, 260, 0), (430, 180, -3), (1020, 100, -7)], 0, 60, drive=0.4), noise("pink", (0.2, 35, 0, 5), -4, 60, lp=4000), tone("saw", move((0, 58), (380, 82)), (30, 1, 1, 60), -9, 180, hold=300, lp=700))

basic(91, "swing_light", "melee", "swing swish whoosh light attack", noise("pink", (0, 1, 1, 1), bp=move((0, 700), (65, 3500), (140, 900)), q=1.5, swell=move((0, 0), (62, 1), (145, 0))))
basic(92, "swing_heavy", "melee", "swing swish whoosh heavy attack", noise("brown", (0, 1, 1, 1), bp=move((0, 200), (150, 1500), (300, 300)), q=1.1, drive=0.2, swell=move((0, 0), (145, 1), (310, 0))), noise("pink", (0, 1, 1, 1), -4, bp=move((0, 260), (150, 2100), (300, 380)), q=1.3, swell=move((0, 0), (150, 1), (300, 0))))
basic(93, "sword_swing", "melee", "sword swing blade slash", noise("pink", (0, 1, 1, 1), bp=move((0, 900), (65, 4200), (150, 1100)), q=1.7, swell=move((0, 0), (60, 1), (160, 0))), struck([(2500, 220, 0), (4040, 170, -3), (5660, 110, -8)], -17, 15))
basic(94, "sword_clash", "melee", "sword clash clang blade metal", noise("white", (0.1, 6, 0, 2), hp=1500, drive=0.3), struck([(1180, 420, -2), (2210, 520, 0), (3170, 400, -1), (4380, 300, -3), (5830, 190, -5), (7300, 110, -8)], -1), struck([(560, 110, 0), (890, 90, -2)], -7))
basic(95, "shield_block", "melee", "shield block metal guard", noise("white", (.1, 14, 0, 3), 0, bp=2800, q=.6, drive=.3), clatter(900, 9000, 110, -3), noise("pink", (.1, 40, 0, 6), 1, bp=800, q=.6, drive=.35), thud(150, 85, 28, 70, -3, drive=.4), noise("white", (2, 80, 0, 12), -9, 8, bp=move((0, 4500), (85, 2300)), q=1.8, uneven=[6, 12]))
basic(96, "punch", "melee", "punch hit fist body", noise("brown", (0.3, 60, 0, 8), lp=1000, hp=70, drive=0.4), thud(160, 70, 26, 55), noise("pink", (0.2, 15, 0, 3), -3, bp=1200, q=0.9, drive=0.3))
basic(97, "heavy_blow", "melee", "hit heavy blunt hammer club", thud(120, 45, 60, 150, drive=0.6), noise("brown", (0.4, 180, 0, 20), -3, lp=1200), noise("white", (0.1, 20, 0, 3), -4, bp=1400, q=0.9, drive=0.4), grains(noise("white", (0.1, 6, 0, 2), -15, 10, bp=2200), 9, 90))
basic(98, "blade_hit", "melee", "blade stab cut hit", struck([(2800, 45, 0), (4270, 28, -4)], -4), noise("brown", (0.3, 60, 0, 8), 0, 4, lp=1300, drive=0.3), noise("pink", (3, 55, 0, 8), -7, 14, bp=move((0, 1500), (55, 600)), q=2.4), snap(-9, 4, 3000))
basic(99, "parry", "melee", "parry deflect blade counter", struck([(1800, 260, 0), (3100, 230, -1), (4700, 180, -3), (6350, 90, -7)]), snap(-4, 5, 2500), noise("white", (0, 1, 1, 1), -9, 6, bp=move((0, 1500), (85, 6500)), q=1.6, swell=move((0, .3), (45, 1), (95, 0))))
basic(100, "weapon_scrape", "melee", "scrape drag blade metal sharpen", noise("white", (18, 1, 1, 70), hold=300, formants=[[move((0, 1300), (200, 2100), (390, 1700)), 9, 0], [move((0, 2500), (200, 3600), (390, 3000)), 11, -2], [5200, 6, -8]], uneven=[11, 13], flow=[40, .2]), struck([(1900, 300, 0), (3230, 240, -3)], -19, 120))

basic(101, "pistol_shot", "gun", "gun gunshot pistol shot small", noise("white", (0.05, 7, 0, 2), hp=700, drive=0.6), noise("pink", (0.2, 90, 0, 10), 0, bp=1100, q=0.45, drive=0.7), thud(180, 65, 35, 70, -1, drive=0.6), noise("pink", (2, 260, 0, 30), -17, 10, bp=850, q=0.6))
basic(102, "heavy_gun_shot", "gun", "gun gunshot rifle heavy sniper cannon", noise("white", (0.05, 9, 0, 2), hp=500, drive=0.7), noise("brown", (0.2, 170, 0, 20), 0, bp=520, q=0.4, drive=0.8), noise("pink", (0.2, 110, 0, 15), -3, bp=1900, q=0.5, drive=0.5), thud(120, 40, 70, 160, 0, drive=0.7), noise("pink", (4, 480, 0, 50), -15, 15, bp=650, q=0.6))
basic(103, "shotgun_shot", "gun", "gun gunshot shotgun blast", noise("white", (0.05, 12, 0, 3), drive=0.7, hp=400), again(noise("pink", (0.1, 40, 0, 6), -2, bp=1700, q=0.5, drive=0.6), (0, 0, 1), (10, -3, .9), (21, -4, 1.15), (34, -6, 1)), noise("brown", (0.2, 200, 0, 25), 0, bp=430, q=0.45, drive=0.7), thud(140, 46, 60, 130, -1, drive=0.6))
basic(104, "automatic_shot", "gun", "gun gunshot machine automatic burst fire", noise("white", (0.05, 6, 0, 2), hp=900, drive=0.6), noise("pink", (0.2, 62, 0, 8), 0, bp=1350, q=0.5, drive=0.7), thud(170, 75, 28, 48, -2, drive=0.5), count=6)
basic(105, "silenced_shot", "gun", "gun gunshot silenced suppressed quiet", noise("pink", (0.4, 34, 0, 5), bp=800, q=1, drive=0.2, lp=3000), tone("sine", fall(300, 130, 25), (0.5, 40, 0, 6), -3, drive=0.2), struck([(2300, 18, 0), (3650, 12, -4)], -17, 22))
basic(106, "dry_fire", "gun", "gun empty dry click trigger", again(struck([(1700, 20, 0), (3000, 14, -3)]), (0, 0, 1), (28, -3, 1.06)), snap(-6, 4, 2500), struck([(250, 34, 0)], -9))
basic(107, "reload", "gun", "gun reload magazine clip", tone("triangle", 610, (0.3, 26, 0, 4), -4), noise("white", (0.1, 18, 0, 3), -6, bp=1700, q=1.4), noise("white", (12, 1, 1, 30), -9, 150, hold=110, bp=move((0, 1800), (140, 3200)), q=1.8, uneven=[12, 10]), struck([(310, 70, 0), (760, 42, -3), (1560, 26, -6)], 0, 330, drive=0.3), noise("pink", (0.1, 12, 0, 3), -4, 330, lp=5000), struck([(2150, 26, 0), (3480, 16, -4)], -5, 455), snap(-9, 4, 2500, 455), count=3)
basic(108, "shell_casing", "gun", "gun shell casing brass drop", again(struck([(2450, 95, 0), (3830, 75, -2), (5120, 45, -5)]), (0, 0, 1), (145, -6, 1.07), (232, -11, .97), (292, -16, 1.12)), again(snap(-9, 2, 4000), (0, 0, 1), (145, -7, 1), (232, -13, 1)))
basic(109, "ricochet", "gun", "gun bullet ricochet", tone("sine", move((0, 3500), (60, 2300), (160, 1200)), (1, 200, 0, 25), fm=[1.41, 2.2, 90], drift=[14, .5]), snap(-5, 4, 2000), noise("white", (2, 130, 0, 20), -14, bp=move((0, 4200), (160, 1500)), q=2.5))
basic(110, "bullet_pass", "gun", "gun bullet pass whizz near", noise("white", (0, 1, 1, 1), bp=move((0, 900), (48, 3500), (100, 600)), q=4, swell=move((0, 0), (46, 1), (58, .6), (110, 0))), snap(-8, 3, 3000, 45))

# ---------------------------------------------------------------- 111 to 130: explosions and energy

basic(111, "explosion_small", "blast", "explosion small grenade blast", noise("white", (0.05, 14, 0, 3), hp=300, drive=0.7), thud(160, 45, 60, 170, drive=0.7), noise("pink", (0.4, 350, 0, 40), -1, lp=move((0, 7000), (350, 700)), drive=0.6), grains(noise("white", (0.1, 9, 0, 2), -14, 60, bp=2100), 24, 420, thin=1.4, fade=12))
basic(112, "explosion_large", "blast", "explosion large huge bomb blast", noise("white", (0.05, 22, 0, 4), -1, hp=200, drive=0.8), thud(80, 28, 260, 700, drive=0.8), noise("brown", (3, 1900, 0, 150), 0, lp=move((0, 5000), (500, 1100), (2000, 260)), drive=0.6, uneven=[60, 6]), noise("pink", (1, 260, 0, 30), -2, bp=900, q=0.4, drive=0.6), grains(noise("white", (0.1, 16, 0, 3), -11, 120, bp=1500, q=1), 55, 1500, low=.5, high=2, thin=1.5, fade=15))
basic(113, "explosion_distant", "blast", "explosion distant far away", thud(75, 34, 200, 600, -1, drive=0.5), noise("brown", (30, 2200, 0, 200), 0, lp=move((0, 700), (2200, 220)), uneven=[110, 7]), noise("pink", (25, 500, 0, 60), -11, bp=420, q=0.7))
basic(114, "explosion_electric", "blast", "explosion electric electrical spark", noise("white", (0.05, 30, 0, 5), hp=1200, drive=0.5), tone("saw", move((0, 700), (60, 880), (130, 520), (260, 300)), (1, 280, 0, 30), -4, fm=[1.73, 5, 200], drift=[12, 4], drive=0.4), thud(140, 48, 50, 140, 0, drive=0.6), grains(noise("white", (0.1, 6, 0, 2), -7, 30, hp=2000), 60, 620, thin=1.4, fade=14))
basic(115, "explosion_magic", "blast", "explosion magic magical arcane", thud(120, 42, 80, 240, drive=0.5), noise("pink", (4, 520, 0, 60), -1, bp=move((0, 400), (300, 4000)), q=1.8, wide=0.5), struck([(1230, 900, 0), (1987, 760, -2), (3140, 560, -4), (4530, 380, -7)], -12, 40, wide=0.7), snap(-5, 20, 1500), stereo=True)
basic(116, "explosion_underwater", "blast", "explosion underwater water deep", thud(110, 35, 160, 480, drive=0.6), noise("brown", (6, 1300, 0, 150), -1, lp=move((0, 900), (200, 450), (1300, 260)), q=1.2, am=[9, .5], drive=0.3), grains(tone("sine", move((0, 210), (90, 380)), (4, 80, 0, 10), -7, 200), 28, 1300, low=.5, high=2.2, thin=1.3, fade=12))
basic(117, "ground_slam", "blast", "slam ground stomp smash", thud(105, 38, 70, 230, drive=0.7), noise("pink", (0.1, 70, 0, 8), -2, bp=950, q=0.7, drive=0.5), noise("brown", (0.5, 260, 0, 30), -3, lp=900), grains(noise("white", (0.1, 13, 0, 2), -8, 35, bp=1700, q=1.2), 24, 330, low=.5, high=1.9, thin=1.3, fade=10))
basic(118, "shockwave", "blast", "shockwave wave force push", noise("brown", (25, 500, 0, 60), lp=move((0, 1500), (500, 150)), drive=0.6), thud(78, 34, 180, 380, -2, 12, drive=0.6), noise("pink", (25, 260, 0, 40), -8, bp=move((0, 1700), (300, 500)), q=0.8))
basic(119, "explosion_debris", "blast", "explosion debris rubble falling", grains(struck([(430, 60, 0), (1010, 32, -4)], -2), 22, 1400, low=.6, high=1.8, thin=1.7, fade=13), grains(noise("pink", (0.1, 30, 0, 4), 0, bp=1000, q=1), 24, 1400, low=.5, high=1.6, thin=1.7, fade=13), grains(struck([(1630, 120, 0), (2710, 70, -4)], -10), 9, 1300, low=.7, high=1.6, thin=1.5, fade=12), grains(noise("white", (0.1, 6, 0, 2), -9, bp=2700), 70, 1500, thin=1.8, fade=18))
basic(120, "cinematic_impact", "blast", "impact cinematic trailer hit boom", thud(90, 30, 220, 1100, drive=0.7), tone("triangle", fall(210, 130, 90), (0.6, 420, 0, 40), -5, drive=0.8, lp=2600), noise("white", (0.05, 16, 0, 3), -3, hp=900, drive=0.5), noise("brown", (4, 1300, 0, 200), -7, lp=move((0, 2600), (1300, 300)), wide=0.6), stereo=True, count=2)

basic(121, "laser", "scifi", "laser shot pulse blaster pew", tone("sine", move((0, 2500), (30, 1050), (90, 180)), (0.4, 120, 0, 12), drive=0.35), snap(-13, 3, 3500))
basic(122, "laser_heavy", "scifi", "laser heavy shot cannon", tone("triangle", move((0, 1200), (60, 380), (180, 70)), (0.6, 230, 0, 20), drive=0.5), thud(150, 100, 25, 120, -3, drive=0.5), noise("pink", (0.3, 110, 0, 12), -6, bp=move((0, 2600), (120, 600)), q=1))
basic(123, "plasma_shot", "scifi", "plasma shot energy gun", tone("sine", move((0, 500), (140, 360)), (0.8, 190, 0, 20), fm=[1.46, 7, 140], drive=0.2), noise("pink", (0.4, 120, 0, 15), -5, bp=move((0, 1900), (130, 500)), q=1.1), thud(170, 80, 30, 70, -6))
basic(124, "energy_charge", "scifi", "energy charge power up weapon", tone("saw", move((0, 100), (1000, 700)), (40, 1, 1, 30), hold=950, lp=move((0, 400), (1000, 5200)), swell=move((0, .35), (1000, 1), (1030, 0))), tone("saw", move((0, 100.7), (1000, 705)), (40, 1, 1, 30), -4, hold=950, lp=move((0, 400), (1000, 5200)), swell=move((0, .35), (1000, 1), (1030, 0))), noise("pink", (0, 1, 1, 1), -9, bp=move((0, 600), (1000, 5000)), swell=move((0, 0), (1000, 1), (1030, 0))), count=2)
basic(125, "energy_beam_loop", "scifi", "energy beam laser continuous", hum("saw", 150, ring=83, lp=3800, drift=[90, .25]), hum("triangle", 151, -4, drive=0.3), bed("white", -14, bp=3200, q=1.2, flow=[70, .3], uneven=[30, 6]), loop=True, seconds=2.0, loud=-23)
basic(126, "energy_impact", "scifi", "energy impact hit plasma", tone("sine", move((0, 900), (80, 300)), (0.4, 130, 0, 15), fm=[1.73, 8, 90], drive=0.3), thud(130, 55, 40, 100, -1, drive=0.5), noise("pink", (0.2, 80, 0, 10), -5, bp=1600, q=0.8), grains(noise("white", (0.1, 5, 0, 2), -14, 20, hp=2500), 16, 170, fade=12))
basic(127, "energy_shield_hit", "scifi", "shield energy hit forcefield", struck([(420, 560, 0), (670, 430, -2), (1090, 280, -4)]), noise("pink", (0.5, 200, 0, 25), -5, bp=move((0, 700), (40, 2700), (90, 1100), (140, 2300), (220, 800)), q=3.5), snap(-10, 5, 2500))
basic(128, "shield_recharge", "scifi", "shield recharge energy restore", tone("sine", move((0, 250), (700, 900)), (60, 1, 1, 60), hold=620, swell=move((0, .4), (680, 1), (760, 0)), vib=[7, .15]), noise("pink", (0, 1, 1, 1), -10, bp=move((0, 500), (700, 3500)), swell=move((0, 0), (640, 1), (740, 0))), struck([(1350, 340, 0), (2700, 190, -9)], -4, 700), count=1)
basic(129, "teleport", "scifi", "teleport warp portal blink", noise("white", (0, 1, 1, 1), bp=move((0, 4000), (260, 200)), q=2.2, swell=move((0, 0), (30, .7), (240, 1), (262, 0))), tone("sine", move((0, 1700), (260, 90)), (10, 1, 1, 8), -5, hold=240, vib=[24, .8]), noise("white", (0.5, 260, 0, 40), 0, 330, bp=move((0, 900), (240, 6500)), q=0.9, wide=0.6), struck([(1480, 380, 0), (2390, 300, -3), (3870, 200, -6)], -9, 330), stereo=True, count=2)
basic(130, "power_down", "scifi", "power down shutdown off machine", tone("saw", move((0, 500), (900, 35)), (4, 1, 1, 30), hold=890, lp=move((0, 4200), (900, 180)), drive=0.2), noise("pink", (0, 1, 1, 1), -17, bp=move((0, 2500), (900, 200)), swell=move((0, 1), (900, 0))), noise("white", (0.1, 8, 0, 2), -5, 930, bp=1900, q=1.5), struck([(420, 34, 0)], -9, 930), count=1)

# ---------------------------------------------------------------- 131 to 150: machines and electricity

basic(131, "electric_motor_loop", "machine", "motor electric small machine", hum("saw", 120, lp=2000, drift=[160, .25], uneven=[90, 2]), hum("sine", 480, -10, drift=[160, .25]), bed("pink", -19, bp=1700, am=[24, .5]), loop=True, seconds=2.0)
basic(132, "servo", "machine", "servo robot arm move motor", tone("triangle", move((0, 200), (70, 560), (230, 650), (300, 430)), (5, 1, 1, 12), hold=290, drive=0.35, vib=[43, .3]), noise("white", (4, 1, 1, 14), -15, hold=290, bp=2000, q=1.4), count=4)
basic(133, "fan_loop", "machine", "fan ventilation air vent", bed("pink", lp=1800, am=[18, .3], uneven=[300, 2]), hum("triangle", 90, -13), loop=True, seconds=4.0)
basic(134, "generator_loop", "machine", "generator engine idle power", hum("triangle", 50, drive=0.4, am=[8, .35], uneven=[110, 4]), hum("saw", 100, -5, lp=1300, am=[8, .45], uneven=[90, 4]), bed("pink", -13, bp=900, am=[8, .6]), loop=True, seconds=3.0)
basic(135, "engine_start", "machine", "engine start car ignition", tone("pulse", move((0, 8), (900, 13), (1100, 35)), (4, 1, 1, 60), hold=1000, width=0.2, lp=1300, drive=0.6), noise("pink", (4, 1, 1, 60), -9, hold=1000, bp=1500, am=[11, .9]), tone("saw", move((0, 45), (250, 98), (900, 70)), (120, 1, 1, 350), 2, 1000, hold=800, lp=move((0, 700), (250, 2300), (900, 1000)), drive=0.6, uneven=[45, 6]), noise("brown", (100, 1, 1, 350), -6, 1000, hold=800, lp=1500, uneven=[40, 6]), loud=-20)
basic(136, "engine_idle_loop", "machine", "engine idle car motor", hum("saw", 55, lp=1000, drive=0.6, am=[12, .4], uneven=[70, 5], drift=[140, .5]), hum("pulse", 27.5, -5, width=0.25, lp=800, drive=0.4), bed("pink", -15, bp=1500, am=[24, .7]), grains(struck([(1900, 14, 0), (3100, 9, -4)], -21), 48, 2000, loose=0, spread=8), loop=True, seconds=2.0)
basic(137, "engine_accelerate", "machine", "engine accelerate car speed rev", tone("saw", move((0, 60), (900, 150), (960, 98), (1900, 190), (1960, 128), (3000, 215)), (60, 1, 1, 200), hold=2800, lp=move((0, 900), (900, 2600), (960, 1300), (1900, 3300), (1960, 1700), (3000, 3900)), drive=0.6, uneven=[40, 4], swell=move((0, .6), (890, 1), (930, .45), (990, .8), (1890, 1), (1930, .45), (1990, .85), (3000, 1))), tone("pulse", move((0, 30), (900, 75), (960, 49), (1900, 95), (1960, 64), (3000, 107)), (60, 1, 1, 200), -5, hold=2800, width=0.3, lp=1500, drive=0.4), noise("pink", (60, 1, 1, 200), -13, hold=2800, bp=move((0, 700), (3000, 2300)), uneven=[60, 5]), loud=-20)
basic(138, "pneumatic_piston", "machine", "piston pneumatic air press", noise("white", (2, 170, 0, 25), hp=2600), struck([(120, 190, 0), (310, 130, -3), (820, 80, -7), (1650, 45, -10)], 0, 150, drive=0.45), noise("pink", (0.1, 25, 0, 4), -4, 150, lp=4500), count=3, loud=-21)
basic(139, "hydraulic_loop", "machine", "hydraulic lift machine move", bed("pink", bp=450, q=1.6, flow=[260, .25], uneven=[210, 4]), hum("saw", 62, -8, lp=600, drift=[200, .6], uneven=[120, 5]), bed("white", -21, bp=2600, uneven=[120, 9]), loop=True, seconds=3.0)
basic(140, "malfunction", "machine", "malfunction broken machine failing", tone("saw", move((0, 120), (300, 120), (330, 84), (420, 118), (800, 112), (840, 66), (980, 104), (1500, 45)), (5, 1, 1, 60), hold=1450, lp=2100, drive=0.3, gate=[35, 210]), noise("white", (3, 1, 1, 40), -14, hold=1450, bp=2100, gate=[15, 90]), grains(struck([(1430, 34, 0), (2570, 20, -4)], -5), 9, 1400, low=.7, high=1.5), loud=-21)

basic(141, "electric_hum_loop", "power", "hum electric mains power", hum("sine", 60), hum("sine", 120, -4), hum("sine", 180, -10), hum("sine", 360, -17), bed("pink", -34, bp=2000), loop=True, seconds=4.0)
basic(142, "transformer_loop", "power", "transformer buzz electric high voltage", hum("sine", 60, drive=1.0), hum("saw", 120, -7, lp=2600, drive=0.3), bed("white", -13, bp=2000, q=4, am=[120, .8]), loop=True, seconds=2.0)
basic(143, "spark", "power", "spark electric zap small", noise("white", (0.05, 8, 0, 2), hp=900, drive=0.4), tone("sine", move((0, 6000), (12, 2000)), (0.1, 16, 0, 3), -3), grains(noise("white", (0.05, 4, 0, 1), -10, 6, hp=2500), 6, 70, fade=8), count=5)
basic(144, "arc_loop", "power", "arc electric lightning tesla", grains(noise("white", (0.05, 6, 0, 2), hp=1200, drive=0.4), 210, 2000, low=.6, high=1.7, spread=16), bed("white", -4, bp=1500, q=1.1, ring=870, gate=[20, 100]), hum("saw", 120, -14, lp=3000, drive=0.4, gate=[40, 160]), loop=True, seconds=2.0)
basic(145, "short_circuit", "power", "short circuit electric fail burst", noise("white", (1, 1, 1, 20), hold=480, bp=1700, q=0.8, gate=[18, 95], drive=0.4), grains(noise("white", (0.05, 7, 0, 2), -2, hp=1800), 45, 500, spread=14), tone("saw", move((0, 120), (250, 112), (520, 32)), (2, 1, 1, 40), -5, hold=470, lp=1900, drive=0.5, swell=move((0, 1), (520, .2), (560, 0)), gate=[40, 140]))
basic(146, "relay_switch", "power", "relay switch click electric", noise("white", (0.05, 7, 0, 2), hp=1200), struck([(800, 17, 0), (2150, 9, -5)], -2), noise("white", (0.05, 5, 0, 2), -9, 18, hp=1800), struck([(930, 12, 0)], -11, 18), count=3)
basic(147, "computer_thinking", "power", "computer processing data beep", again(tone("sine", 1200, (1.5, 1, 1, 5), hold=16), (0, 0, 1), (38, -3, 1.5), (77, -5, .82), (300, -1, 1.92), (339, -3, 1.2), (590, 0, .67), (640, -4, 1.33), (676, -3, 1.71), (709, -6, 1.33), (930, -3, .9)), count=4, seconds=1.1)
basic(148, "scanner", "power", "scanner scan sweep sensor", tone("sine", move((0, 1500), (350, 1900)), (20, 1, 1, 50), hold=290, vib=[31, .25]), noise("pink", (0, 1, 1, 1), -11, bp=move((0, 1200), (350, 3400)), q=2, swell=move((0, 0), (90, 1), (360, 0))), count=1)
basic(149, "radio_static_loop", "power", "radio static noise interference", bed("white", hp=400, lp=4000, uneven=[35, 9]), tone("sine", 1900, (0, 1, 1, 1), -21, drift=[260, 7], swell=move((0, 0), (700, 0), (900, 1), (1500, .4), (1700, 0), (4000, 0))), loop=True, seconds=4.0)
basic(150, "radio_squelch", "power", "radio squelch walkie talkie end", noise("white", (0.5, 1, 1, 10), hold=66, bp=move((0, 1500), (55, 1600), (78, 700)), q=1.6, drive=0.2), snap(-10, 3, 2000), count=3)

# ---------------------------------------------------------------- 151 to 170: weather, fire and water

_CRACKLE = noise("white", (0.1, 9, 0, 2), 0, bp=1900, q=1.1, drive=0.2)
basic(151, "candle_loop", "air", "candle flame fire small", bed("pink", lp=1200, uneven=[190, 9]), grains({**_CRACKLE, "db": -9}, 9, 6000, low=.6, high=1.8, spread=14), loop=True, seconds=6.0)
basic(152, "campfire_loop", "air", "fire campfire crackle wood burning", bed("brown", lp=900, hp=70, uneven=[230, 7]), bed("pink", -8, bp=1300, q=.6, uneven=[110, 9]), grains({**_CRACKLE, "db": 2}, 100, 8000, low=.37, high=2.6, spread=20), grains(noise("white", (0.1, 22, 0, 3), 3, bp=1100, q=1.3, drive=0.3), 15, 8000, low=.6, high=1.8, spread=12), loop=True, seconds=8.0, stereo=True)
basic(153, "large_fire_loop", "air", "fire large blaze burning inferno", bed("brown", lp=2000, hp=60, uneven=[170, 8], drive=0.3, wide=0.5), bed("pink", -7, bp=1000, q=.6, uneven=[90, 9], wide=0.7), grains({**_CRACKLE, "db": 0, "wide": 0.7}, 260, 8000, low=.37, high=2.6, spread=20), loop=True, seconds=8.0, stereo=True, loud=-24)
basic(154, "torch_ignite", "air", "torch ignite light fire start", noise("white", (0.4, 60, 0, 8), -2, hp=1100), noise("brown", (60, 1, 1, 400), 0, 20, hold=250, lp=move((0, 2600), (250, 1100), (700, 500)), drive=0.3, uneven=[50, 7]), grains({**_CRACKLE, "db": -9, "at": 130}, 14, 700, low=.5, high=2), count=3, loud=-22)
basic(155, "wind_loop", "air", "wind gentle breeze", bed("pink", bp=600, q=0.6, flow=[1900, .6], uneven=[1500, 9], wide=0.6), bed("brown", -8, lp=300, uneven=[1700, 6]), loop=True, seconds=10.0, stereo=True)
basic(156, "wind_gust", "air", "wind strong gust storm", noise("pink", (0, 1, 1, 1), bp=move((0, 300), (420, 1800), (1900, 500)), q=0.9, swell=move((0, 0), (400, 1), (900, .55), (1950, 0)), uneven=[120, 6], wide=0.6), noise("brown", (0, 1, 1, 1), -4, lp=600, swell=move((0, 0), (450, 1), (1950, 0))), stereo=True, count=3, loud=-22)
basic(157, "wind_gap_loop", "air", "wind whistle gap window howling", bed("white", bp=1000, q=16, flow=[1500, .5], uneven=[1100, 13]), bed("white", -6, bp=1420, q=20, flow=[1300, .4], uneven=[900, 15]), bed("pink", -7, bp=500, q=.6, uneven=[1500, 7], wide=0.6), loop=True, seconds=10.0, stereo=True)
basic(158, "rain_loop", "air", "rain weather drizzle", grains(noise("white", (0.2, 7, 0, 2), bp=3200, q=1, wide=0.8), 2400, 8000, low=.4, high=2.6, spread=16), bed("pink", -9, hp=500, wide=0.8), loop=True, seconds=8.0, stereo=True)
basic(159, "hail_loop", "air", "hail weather ice storm", grains(noise("white", (0.1, 6, 0, 2), bp=2900, q=1, wide=0.8), 560, 6000, low=.5, high=2, spread=16), grains(tone("triangle", 1800, (0.2, 12, 0, 2), -4, wide=0.8), 210, 6000, low=.55, high=1.7, spread=14), grains(struck([(290, 70, 0), (710, 35, -4)], -6), 26, 6000, low=.6, high=1.5, spread=12), bed("pink", -20, hp=400, wide=0.8), loop=True, seconds=6.0, stereo=True)
basic(160, "thunder", "air", "thunder lightning storm", noise("white", (1, 130, 0, 20), -5, bp=1100, q=0.5, uneven=[14, 14], drive=0.4), grains(noise("brown", (14, 520, 0, 60), 0, 40, lp=420, drive=0.5), 9, 1700, low=.7, high=1.5, spread=8, thin=1.3, fade=8), noise("brown", (0, 1, 1, 1), -3, lp=move((0, 600), (3600, 170)), swell=move((0, 0), (260, 1), (1500, .55), (3800, 0)), uneven=[130, 9]), stereo=True, count=3, loud=-17)

_DROP = tone("sine", move((0, 700), (8, 620), (45, 1800)), (0.5, 80, 0, 8))
basic(161, "water_drop", "water", "water drop drip droplet", {**_DROP, "hz": move((0, 1800), (12, 980), (45, 700))}, tone("sine", move((0, 760), (60, 1240)), (3, 60, 0, 8), -9, 14), noise("white", (0.2, 8, 0, 2), -17, bp=2600, q=3), count=5)
basic(162, "dripping_loop", "water", "water dripping cave leak", again({**_DROP, "hz": move((0, 1700), (12, 940), (45, 690))}, (0, 0, 1), (1130, -4, 1.19), (1320, -11, .87), (2710, -2, .9), (4020, -5, 1.31), (4230, -13, 1.05), (5280, -3, .97)), loop=True, seconds=6.5)
_PLIP = tone("sine", move((0, 620), (50, 1150)), (1, 48, 0, 6))
basic(163, "splash_small", "water", "water splash small plop", noise("pink", (1.5, 180, 0, 20), bp=1500, q=0.7), again({**_PLIP, "db": -7, "at": 25}, (0, 0, 1), (55, -3, 1.4), (118, -6, .8)), grains(noise("white", (0.2, 7, 0, 2), -11, 30, hp=2500), 24, 220, fade=12), count=4)
basic(164, "splash_large", "water", "water splash large dive", noise("brown", (1, 200, 0, 25), 0, lp=900, drive=0.3), thud(120, 60, 60, 120, -5), noise("white", (14, 520, 0, 60), -3, 10, bp=move((0, 1200), (120, 3400), (600, 2100)), q=0.6), grains({**_PLIP, "db": -11, "at": 90}, 26, 620, low=.5, high=2.2, thin=1.3, fade=10), grains(noise("white", (0.2, 7, 0, 2), -10, 80, hp=2600), 60, 700, thin=1.3, fade=14), loud=-20)
basic(165, "stream_loop", "water", "water stream river brook flowing", bed("pink", bp=420, q=2.5, flow=[210, .4], uneven=[150, 6], wide=.5), bed("pink", -3, bp=900, q=2.5, flow=[150, .5], uneven=[110, 7], wide=.7), bed("pink", -5, bp=1700, q=2, flow=[120, .4], uneven=[90, 7], wide=.8), bed("white", -13, bp=3000, q=1, uneven=[160, 6], wide=.8), grains({**_PLIP, "db": -8, "wide": 0.6}, 240, 8000, low=.45, high=2.3, spread=16), loop=True, seconds=8.0, stereo=True)
basic(166, "pour", "water", "water pour pouring liquid bottle", noise("pink", (0, 1, 1, 1), -2, bp=move((0, 700), (1300, 1300)), q=1.3, swell=move((0, 0), (120, 1), (1150, .8), (1500, 0)), uneven=[45, 7]), grains({**_PLIP, "db": -3}, 85, 1350, low=.55, high=2, spread=12), grains({**_PLIP, "db": -9, "at": 1300}, 6, 420, low=.8, high=1.9, thin=1.4, fade=8))
_BUBBLE = tone("sine", move((0, 330), (70, 560)), (6, 85, 0, 10))
basic(167, "bubbling_loop", "water", "water bubbles bubbling potion", grains(_BUBBLE, 62, 4000, low=.6, high=2.4, spread=13), grains(noise("pink", (3, 40, 0, 8), -16, bp=700, q=2), 30, 4000), loop=True, seconds=4.0)
basic(168, "boiling_loop", "water", "water boiling kettle cooking", grains(_BUBBLE, 190, 4000, low=.6, high=2.6, spread=15), grains({**_BUBBLE, "db": -1, "hz": move((0, 170), (90, 290))}, 12, 4000, low=.8, high=1.3), bed("white", -21, hp=2500, uneven=[60, 5]), bed("pink", -13, bp=600, uneven=[45, 7]), loop=True, seconds=4.0)
basic(169, "underwater_loop", "water", "underwater ambience deep sea", bed("brown", lp=500, hp=45, uneven=[900, 5], wide=.5), bed("brown", -2, bp=230, q=3.5, flow=[1400, .5], uneven=[1100, 8]), grains({**_BUBBLE, "db": -11, "lp": 700}, 16, 9000, low=.6, high=1.5, spread=12), loop=True, seconds=9.0, stereo=True)
basic(170, "ice_forming", "water", "ice freeze freezing frost forming", grains(noise("white", (0.1, 5, 0, 1), -3, hp=3500), 42, 850, low=.7, high=1.5, spread=14), noise("white", (0, 1, 1, 1), -9, bp=move((0, 1800), (900, 5200)), q=3, swell=move((0, 0), (500, 1), (950, 0))), grains(struck([(2300, 700, 0), (3510, 480, -3), (5230, 300, -6)], -8, 100), 6, 650, low=.8, high=1.4), count=2)

# ---------------------------------------------------------------- 171 to 200: magic, creatures and places

basic(171, "spell_small", "magic", "spell magic cast small", noise("white", (0, 1, 1, 1), -4, bp=move((0, 700), (110, 4800)), q=1.4, swell=move((0, 0), (90, 1), (150, 0))), tone("sine", 900, (1, 230, 0, 30), 0, 70, fm=[2.76, 2.4, 120]), again(struck([(1800, 130, 0), (3130, 80, -4)], -12), (170, 0, 1), (250, -6, 1), (330, -12, 1)), count=3)
basic(172, "spell_fire", "magic", "spell magic fire fireball flame", noise("white", (0.3, 90, 0, 10), 0, hp=900, drive=0.4), noise("brown", (14, 620, 0, 70), 0, 8, lp=move((0, 4200), (260, 1500), (650, 500)), drive=0.5, uneven=[35, 7]), thud(130, 48, 60, 160, 0, drive=0.5), grains({**_CRACKLE, "db": -6, "at": 90}, 46, 850, low=.5, high=2.2, thin=1.3, fade=12), count=3)
basic(173, "spell_ice", "magic", "spell magic ice frost cold", struck([(1300, 520, 0), (2200, 480, -2), (3700, 400, -4), (5230, 220, -8)], wide=.3), noise("white", (0, 1, 1, 1), -4, bp=move((0, 2400), (300, 8000)), q=1.3, swell=move((0, 0), (90, 1), (420, 0))), snap(-4, 14, 3000), grains(noise("white", (0.1, 5, 0, 1), -9, 60, hp=4000), 26, 420, fade=12), count=3)
basic(174, "spell_lightning", "magic", "spell magic lightning thunder bolt", noise("white", (0.05, 24, 0, 4), 0, hp=500, drive=0.8), noise("white", (1, 1, 1, 60), -4, 10, hold=300, bp=1600, q=.7, ring=640, gate=[14, 60], drive=0.4), thud(125, 60, 40, 130, 0, drive=0.7), grains(noise("white", (0.05, 7, 0, 2), -5, 20, hp=1500), 60, 480, fade=14), noise("brown", (10, 480, 0, 60), -7, 20, lp=700), count=3)
basic(175, "heal", "magic", "spell magic heal healing restore", tone("sine", 400, (120, 1, 1, 420), hold=260, vib=[4.5, .1]), tone("sine", 800, (150, 1, 1, 400), -4, 110, hold=230, vib=[5, .1]), tone("sine", 1200, (150, 1, 1, 380), -11, 160, hold=200), tone("sine", 1600, (170, 1, 1, 380), -9, 220, hold=200, vib=[5.5, .1]), noise("white", (0, 1, 1, 1), -25, hp=5000, wide=.8, swell=move((0, 0), (450, 1), (1000, 0))), stereo=True, count=1, loud=-21)
basic(176, "poison", "magic", "spell magic poison toxic acid", grains(tone("sine", move((0, 420), (90, 240)), (5, 95, 0, 12)), 24, 1100, low=.6, high=2.1, spread=10), noise("pink", (60, 1, 1, 200), -5, hold=900, bp=650, q=6, flow=[110, .6], uneven=[60, 9]), noise("white", (40, 1, 1, 200), -21, hold=900, hp=3000, uneven=[50, 8]))
basic(177, "curse", "magic", "spell magic curse dark evil", tone("triangle", move((0, 90), (1400, 82)), (350, 1, 1, 1000), hold=700, ring=37, drive=0.5, lp=move((0, 500), (600, 1900), (1500, 700)), drift=[180, .8]), noise("brown", (400, 1, 1, 1000), -4, hold=650, bp=420, q=2.5, flow=[240, .5], uneven=[150, 7]), noise("white", (500, 1, 1, 900), -17, hold=500, formants=[[700, 8, 0], [1150, 9, -3], [2600, 9, -8]], uneven=[90, 12]), count=2)
basic(178, "barrier_loop", "magic", "barrier shield magic protective aura", hum("sine", 220, vib=[.5, .08]), hum("sine", 440, -5, vib=[.75, .08], uneven=[700, 5]), hum("sine", 660, -9, vib=[1.25, .08], uneven=[500, 8]), hum("sine", 1320, -20, uneven=[400, 14]), bed("white", -27, bp=5200, uneven=[260, 10], wide=.8), loop=True, seconds=4.0, stereo=True, loud=-25)
basic(179, "summon", "magic", "spell magic summon portal appear", noise("brown", (0, 1, 1, 1), -2, lp=1100, drive=0.3, swell=move((0, 0), (1480, 1), (1520, 0))), noise("pink", (0, 1, 1, 1), -4, bp=move((0, 250), (1500, 2600)), q=4, swell=move((0, 0), (1480, 1), (1530, 0)), wide=.5), noise("pink", (0, 1, 1, 1), -7, bp=move((0, 420), (1500, 4300)), q=5, swell=move((0, 0), (1480, 1), (1530, 0)), wide=.5), struck([(311, 1500, 0), (523, 1300, -3), (887, 1000, -5), (1490, 700, -9)], -7, 1500), thud(105, 36, 120, 420, 1, 1500, drive=0.6), stereo=True, count=2)
basic(180, "dispel", "magic", "spell magic dispel remove break", noise("white", (0.4, 70, 0, 10), 0, hp=1800), tone("sine", move((0, 2300), (350, 700)), (1, 330, 0, 30), -4), tone("sine", move((0, 3480), (350, 1010)), (1, 240, 0, 30), -9), tone("sine", move((0, 1510), (350, 430)), (1, 380, 0, 30), -8), grains(struck([(3100, 70, 0), (4650, 45, -4)], -9, 20), 16, 340, low=.6, high=1.5, thin=1.6, fade=14))

basic(181, "chirp", "beast", "creature chirp small animal cute", again(tone("sine", move((0, 2000), (40, 3000), (90, 1800)), (4, 1, 1, 14), hold=76, fm=[.5, .8, 0]), (0, 0, 1), (135, -3, 1.08), (225, -5, .95)), count=5, loud=-22)
basic(182, "insect_loop", "beast", "insect buzz fly bee bug", hum("saw", 180, vib=[40, .7], bp=1500, q=.8, drift=[130, 1.2], uneven=[80, 8]), hum("saw", 182, -5, bp=2700, q=1.2, drift=[170, 1.2], uneven=[60, 9]), loop=True, seconds=3.0, loud=-24)
basic(183, "croak", "beast", "frog croak toad", tone("pulse", move((0, 96), (180, 82)), (12, 1, 1, 50), hold=130, width=.22, formants=[[500, 5, 0], [1200, 6, -3], [2300, 6, -13]], am=[31, .75], drift=[25, .6]), noise("pink", (12, 1, 1, 50), -19, hold=130, bp=900), count=4)
basic(184, "bird_call", "beast", "bird call sing forest", tone("sine", move((0, 2100), (60, 3400), (130, 2700)), (6, 1, 1, 24), hold=112, vib=[26, .3]), tone("sine", move((0, 3600), (50, 2500), (150, 3100)), (6, 1, 1, 26), -2, 210, hold=128), again(tone("sine", move((0, 3900), (45, 2900)), (4, 1, 1, 12), -4, 420, hold=36), (0, 0, 1), (75, -1, 1.04), (150, -3, 1.08)), noise("white", (0.5, 12, 0, 3), -26, hp=3000), count=5, loud=-22)
basic(185, "growl", "beast", "creature growl beast monster angry", tone("saw", move((0, 58), (300, 71), (900, 54)), (80, 1, 1, 200), hold=720, formants=[[move((0, 300), (450, 420), (900, 310)), 3.5, 0], [move((0, 820), (450, 1080), (900, 860)), 4, -4], [2300, 3, -14]], uneven=[23, 13], drift=[34, 2.6], drive=0.6), noise("brown", (80, 1, 1, 200), -4, hold=720, formants=[[380, 2.5, 0], [980, 3, -3]], am=[29, .7], uneven=[30, 10]), tone("saw", move((0, 29), (300, 35), (900, 27)), (90, 1, 1, 200), -5, hold=700, lp=700, drift=[40, 2], uneven=[27, 10], drive=0.6))
basic(186, "roar", "beast", "creature roar monster dragon beast big", tone("saw", move((0, 62), (280, 96), (1100, 52)), (60, 1, 1, 260), hold=880, formants=[[move((0, 280), (380, 640), (1100, 300)), 3, 0], [move((0, 760), (380, 1350), (1100, 800)), 3.5, -3], [move((0, 2000), (380, 2900), (1100, 2100)), 4, -9]], uneven=[19, 12], drift=[27, 3], drive=0.8), tone("pulse", move((0, 124), (280, 191), (1100, 104)), (60, 1, 1, 260), -6, hold=880, width=.3, formants=[[move((0, 420), (380, 900), (1100, 450)), 3, 0], [1900, 4, -6]], drift=[23, 3], uneven=[21, 13], drive=0.6), noise("pink", (70, 1, 1, 280), -4, hold=860, formants=[[move((0, 500), (380, 1200), (1100, 550)), 1.6, 0], [2700, 2, -4]], am=[33, .6], uneven=[24, 8], drive=0.4), tone("sine", move((0, 48), (280, 62), (1100, 40)), (80, 1, 1, 260), -5, hold=860, drive=0.7, uneven=[31, 8]))
basic(187, "hiss", "beast", "creature hiss snake", noise("white", (40, 1, 1, 150), hold=500, hp=1800, uneven=[33, 5]), noise("white", (40, 1, 1, 150), -5, hold=500, bp=5200, q=2, flow=[120, .25]), count=3, loud=-21)
basic(188, "breath", "beast", "breath breathing pant exhausted", noise("pink", (0, 1, 1, 1), -3, formants=[[move((0, 800), (420, 1000)), 1.6, 0], [1700, 2, -2], [3300, 2, -9]], swell=move((0, 0), (260, 1), (430, 0))), noise("pink", (0, 1, 1, 1), 0, 520, formants=[[move((0, 760), (640, 560)), 1.5, 0], [1450, 2, -3], [2800, 2, -11]], swell=move((0, 0), (110, 1), (330, .55), (660, 0))), count=4, loud=-24)
basic(189, "pain_grunt", "beast", "grunt pain hurt voice hit", tone("pulse", move((0, 124), (50, 132), (180, 98)), (10, 1, 1, 60), hold=125, width=.18, formants=[[move((0, 660), (180, 540)), 5, 0], [1100, 6, -4], [2450, 6, -13]], drift=[22, .9], uneven=[14, 6], drive=0.35), noise("pink", (5, 1, 1, 70), -11, hold=120, formants=[[700, 2, 0], [1500, 2, -3]], uneven=[12, 6]), count=5)
basic(190, "robot_chirp", "beast", "robot voice chirp droid beep", tone("pulse", move((0, 250), (58, 250), (60, 380), (118, 380), (120, 310), (178, 310), (180, 520), (260, 470)), (2, 1, 1, 14), hold=250, width=.35, formants=[[move((0, 500), (120, 1100), (260, 700)), 5, 0], [move((0, 1700), (120, 1200), (260, 2300)), 6, -2]], swell=move((0, 1), (54, 1), (59, .2), (64, 1), (114, .9), (119, .2), (124, .8), (174, .8), (179, .2), (184, 1), (265, 1), (285, 0)), drive=0.3), count=6)

basic(191, "room_tone_loop", "world", "ambience room indoor quiet interior", bed("pink", lp=1500, uneven=[1700, 2.5], wide=.5), hum("sine", 100, -15, drive=.3, uneven=[1300, 3]), loop=True, seconds=10.0, stereo=True)
basic(192, "cave_loop", "world", "ambience cave dungeon dark", bed("brown", lp=420, hp=40, uneven=[1500, 5], wide=.6), bed("pink", -10, bp=240, q=9, flow=[2100, .35], uneven=[1500, 9]), bed("pink", -13, bp=430, q=10, flow=[1800, .3], uneven=[1300, 10]), again({**_DROP, "hz": move((0, 1500), (12, 860), (45, 640)), "db": -5}, (900, 0, 1), (3400, -6, 1.21), (3590, -13, .9), (6900, -3, .88), (9800, -8, 1.1)), loop=True, seconds=12.0, stereo=True)
basic(193, "industrial_loop", "world", "ambience industrial factory machinery", hum("triangle", 50, -2, drive=.4, uneven=[500, 4]), hum("saw", 100, -9, lp=800, uneven=[430, 5]), bed("pink", -4, lp=1500, am=[6, .3], uneven=[900, 4], wide=.6), again(struck([(530, 520, 0), (1270, 380, -4), (2140, 210, -9)], -11), (1100, 0, 1), (4300, -5, .83), (4950, -9, 1.18), (8200, -3, .94)), again(noise("pink", (0.5, 260, 0, 30), -2, bp=420, q=.9, drive=.3), *[(i * 1250 + d, -5 * (d > 0), 1 - .3 * (d > 0)) for i in range(8) for d in (0, 410)]), noise("white", (0, 1, 1, 1), -13, bp=2600, swell=move((0, 0), (2350, 0), (2450, 1), (3100, 0), (7350, 0), (7450, .8), (8000, 0), (10000, 0))), loop=True, seconds=10.0, stereo=True)
basic(194, "alien_loop", "world", "ambience alien planet strange", hum("sine", 90, drift=[2300, .5]), hum("sine", 143, -4, drift=[1900, .6], uneven=[1600, 9]), hum("sine", 231, -8, drift=[1700, .7], uneven=[1300, 12]), bed("pink", -8, bp=700, q=7, flow=[1700, 1.1], uneven=[1200, 9], wide=.7), again(tone("sine", move((0, 620), (300, 910), (900, 540)), (180, 1, 1, 420), -13, hold=420, fm=[1.41, 2, 700]), (1800, 0, 1), (6300, -5, .74), (9700, -3, 1.2)), loop=True, seconds=12.0, stereo=True)
basic(195, "vehicle_pass", "world", "vehicle car pass drive by", tone("saw", move((0, 118), (850, 113), (1150, 92), (2300, 86)), (0, 1, 1, 1), lp=move((0, 700), (950, 3000), (2300, 420)), drive=.5, uneven=[60, 4], swell=move((0, .03), (500, .2), (950, 1), (1300, .45), (2400, 0))), noise("pink", (0, 1, 1, 1), 0, bp=move((0, 500), (950, 1700), (2300, 420)), q=.5, swell=move((0, .03), (550, .2), (980, 1), (1350, .4), (2400, 0))), count=3, loud=-20)
basic(196, "tire_skid", "world", "tire skid car brake drift", noise("pink", (20, 1, 1, 160), hold=700, bp=1500, q=4, flow=[60, .25], uneven=[30, 6]), tone("triangle", 800, (30, 1, 1, 160), -3, hold=690, drift=[45, 1.6], uneven=[26, 8], drive=.4), tone("saw", 1190, (40, 1, 1, 150), -13, hold=670, drift=[40, 1.4], uneven=[24, 9], lp=5000), count=3, loud=-20)
basic(197, "brake_squeal", "world", "brake squeal train stop", tone("sine", 2300, (260, 1, 1, 190), hold=750, drift=[120, .25], uneven=[26, 8], drive=.2), tone("sine", 2470, (300, 1, 1, 180), -3, hold=700, drift=[140, .25], uneven=[31, 9]), noise("white", (200, 1, 1, 200), -11, hold=780, bp=2400, q=5, uneven=[28, 8]), noise("pink", (150, 1, 1, 220), -10, hold=800, bp=700, uneven=[40, 6]), count=2, loud=-22)
basic(198, "transition_whoosh", "world", "transition whoosh scene change swipe", noise("pink", (0, 1, 1, 1), bp=move((0, 250), (330, 5000), (600, 500)), q=1, swell=move((0, 0), (320, 1), (610, 0)), wide=.6), noise("brown", (0, 1, 1, 1), -7, bp=move((0, 120), (330, 700), (600, 160)), swell=move((0, 0), (320, 1), (600, 0))), stereo=True, count=3, loud=-19)
basic(199, "reverse_swell", "world", "transition reverse riser anticipation", noise("white", (0, 1, 1, 1), bp=move((0, 700), (700, 3300)), q=1.3, swell=move((0, 0), (350, .18), (690, 1), (702, 0)), wide=.6), hum("sine", 523, -9, swell=move((0, 0), (350, .1), (690, 1), (702, 0))), hum("sine", 887, -11, swell=move((0, 0), (350, .1), (690, 1), (702, 0))), hum("sine", 1490, -14, swell=move((0, 0), (400, .1), (690, 1), (702, 0))), stereo=True, seconds=0.71, count=2, loud=-20)
basic(200, "transition_impact", "world", "transition impact scene hit", noise("white", (0.1, 18, 0, 3), -3, bp=1300, q=.6, drive=.5), thud(100, 35, 130, 420, drive=.7), noise("pink", (2, 800, 0, 90), -5, lp=move((0, 5200), (800, 400)), wide=.6), stereo=True, count=2, loud=-15)


# ---------------------------------------------------------------- from the tables to a sound

_TIMED = ("bp", "lp", "hp", "hz")


def _varied(layer: Layer, rs: np.random.RandomState, pitch: float, length: float, bright: float, loop: bool) -> Layer:
    """Another take of a layer: a little higher or lower, longer or shorter, brighter or darker. What it says stays the same."""
    own = pitch * rs.uniform(0.994, 1.006)

    def scaled(value: Any, by: float) -> Any:
        return [[p[0], round(p[1] * by, 3)] for p in value] if isinstance(value, list) else round(value * by, 3)
    for key, by in (("hz", own), ("bp", bright * own), ("lp", bright), ("hp", bright)):
        if key in layer:
            layer[key] = scaled(layer[key], by)
    if "formants" in layer:
        layer["formants"] = [[scaled(hz, bright), q, db] for hz, q, db in layer["formants"]]
    if "partials" in layer:
        layer["partials"] = [[round(hz * own * rs.uniform(0.992, 1.008), 2), round(ms * length * rs.uniform(0.92, 1.08), 2), round(db + rs.uniform(-1.2, 1.2), 2)] for hz, ms, db in layer["partials"]]
    if "env" in layer and not loop:
        a, d, s, r = layer["env"]
        layer["env"] = [a, round(d * length, 2), s, r]
    if "repeat" in layer:
        layer["repeat"] = [[round(ms * (1 if i == 0 else rs.uniform(0.95, 1.05)), 2), round(db + rs.uniform(-1, 1), 2), round(k * rs.uniform(0.99, 1.01), 4)] for i, (ms, db, k) in enumerate(layer["repeat"])]
    return layer


def _lasts(layer: Layer) -> float:
    """Seconds until a layer has died away."""
    seconds = _length(layer) / RATE
    if "grains" in layer:
        seconds += layer["grains"]["over"] / 1000
    if "repeat" in layer:
        seconds += max(r[0] for r in layer["repeat"]) / 1000
    return seconds


def build(name: str, seed: int, number: int = 0) -> dict[str, Any]:
    """One version of a basic sound, as the layers of an effects project. The first version is the table's own numbers."""
    b = BASICS[name]
    rs = np.random.RandomState([seed, zlib.crc32(name.encode()), number])
    spread = 1.0 if number else 0.0
    pitch, length, bright = 2 ** (rs.uniform(-0.6, 0.6) / 12 * spread), 1 + rs.uniform(-0.1, 0.1) * spread, 1 + rs.uniform(-0.07, 0.07) * spread
    layers = []
    for i, layer in enumerate(b.layers(), 1):
        db, at = layer.pop("db"), layer.pop("at")
        layer.update({k: v for k, v in b.more.items() if k in ("hp", "lp")})
        if number:
            layer, db = _varied(layer, rs, pitch, length, bright, b.loop), db + (rs.uniform(-1.2, 1.2) if i > 1 else 0)
        if b.loop:
            layer["round"], seconds = True, b.seconds
        else:
            seconds = min(120, max(0.012, _lasts(layer) if not b.seconds else b.seconds - at / 1000))
        layers.append({"id": f"layer_{i}", "make": {"kind": "patch", "seconds": round(float(seconds), 4), "seed": int(rs.randint(1 << 31)), "patch": layer},
                       "db": round(float(db), 2), **({"at": round(at / 1000, 5)} if at else {})})
    whole = b.seconds or max(x.get("at", 0) + x["make"]["seconds"] for x in layers)
    return {"seconds": round(float(whole), 4), "channels": 2 if b.stereo else 1, **({"loop": True} if b.loop else {}), "layers": layers}


SMALL_WORDS = set("a an the of on in for with to and or my me some please sound sounds effect effects noise basic simple starter default".split())


def _fits(word: str, b: Basic) -> bool:
    known = {*b.words.split(), *b.name.split("_"), b.group}
    return bool({word, word.rstrip("s"), word.removesuffix("ing"), word.removesuffix("es"), word + "s"} & known)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def find(words: str, strict: bool = False) -> list[Basic]:
    """Basic sounds for a number, a name, a group or plain words. No words mean all of them. Those that fit equally well come in their order.

    One word may be unknown among several, unless it is strict.
    """
    text = " ".join(words.lower().split())
    if text.replace(" ", "_") in BASICS:
        return [BASICS[text.replace(" ", "_")]]
    if text.isdigit():
        return [b for b in BASICS.values() if b.number == int(text)]
    if group := next((g for g, (about, _, _) in GROUPS.items() if text in (g, about.lower())), None):
        return [b for b in BASICS.values() if b.group == group]
    wanted = [w for w in _words(text) if w not in SMALL_WORDS]
    if not wanted:
        return [] if strict or set(_words(text)) - {"all", *SMALL_WORDS} else list(BASICS.values())
    scored = [(sum(_fits(w, b) for w in wanted), b) for b in BASICS.values()]
    best = max(s for s, _ in scored)
    return [b for s, b in scored if s == best] if best and best >= len(wanted) - (0 if strict else 1) else []


def asked(text: str, strict: bool = False) -> list[tuple[Basic, str]]:
    """The basic sounds that a request names, each with the words that say how it should differ, such as "a basic laser, darker"."""
    found: list[tuple[Basic, str]] = []
    for piece in re.split(r"[,;.]|\band\b", text.lower()):
        matches = find(" ".join(w for w in _words(piece) if w not in SMALL_WORDS), strict) if piece.strip() else []
        if not matches:
            if found and not strict:
                found = [(b, f"{more}, {piece.strip()}") for b, more in found]
            elif piece.strip():
                return []
            continue
        several = any(w.endswith("s") and _fits(w, matches[0]) for w in _words(piece))
        for b in matches if several and not strict else matches[:1]:
            rest = " ".join(w for w in re.findall(r"[a-z]+", piece) if not _fits(w, b) and w not in ("basic", "simple", "starter"))
            found.append((b, rest))
    return list({b.name: (b, more) for b, more in found}.values())
