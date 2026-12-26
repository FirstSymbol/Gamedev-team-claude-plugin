"""Hold-out levels of the level bench. Do not tune on these: run them once, at the end (grade.py hold). Same form as levels_dev.py.

Different geometry on purpose: moved 1 km off the origin, rotated 31 degrees, centimetres, irregular outlines, ramps, three storeys, two teams.
"""
import math

from _lv import Level, clutter, drop, new, put, transform


def _untag(d, room, *goals):
    put(d, room, use="room")
    drop(d, *goals)


# ------------------------------------------------------------------ 1. laboratory after a room spec, 1 km off the origin
DX1, DY1 = 1000.0, -500.0


def lab():
    L = Level("h1_lab", dict(width=0.7, speed=3.5, eye=1.65), dict(sight_max=25, cover_gap=9), wall=0.25).floor("G", 0, 4)
    L.room("airlock", -9, 4, 0, 9, "start", height=3).room("lab", 0, 0, 8, 12, "combat").room("bay", 8, 1, 20, 12, "exit", height=5)
    L.room("store", 0, 12, 5, 17, "reward", height=3).room("service", 5, 12, 20, 14.5, "corridor", height=2.8)
    L.door("D1", 0, 6.5, 1.6, 2.3).door("D2", 8, 6, 3.6, 3.8).door("d_store", 2, 12, 1.2).door("d_sv1", 6.5, 12, 1.2).door("d_sv2", 17, 12, 1.2)
    L.win("w_obs", 0, 10.2, 1.6, 1.2, 1.1)
    L.box("landmarks", "centrifuge", 4, 6.5, 1.8, 2.8, 2.6).box("landmarks", "truck", 17.4, 5.5, 2.2, 4.6, 3)
    L.box("cover", "bench1", 2.6, 2.6, 2.4, 0.8, 1.0).box("cover", "bench2", 5.4, 9.9, 2.4, 0.8, 1.0).box("cover", "cab", 6.9, 1.2, 1.2, 1.0, 2.1).box("cover", "crate", 12, 9.4, 1.2, 1.2, 1.1)
    L.box("cover", "pallet", 11.4, 3.2, 1.2, 1.2, 1.1)
    L.spawn("S1", -5.5, 6.5, 0).spawn("E1", 18.4, 2.0, 165, "enemy").spawn("E2", 6.9, 2.6, 110, "enemy")
    L.goal("F1", 19, 10.4, "exit").goal("r_store", 3.6, 15.8, "reward")
    L.node("N1", -1.2, 6.5).node("N2", 9.4, 6)
    L.path("main", "critical", ["S1", "D1", "D2", "N2", "F1"], 7.8).path("svc", "flank", ["D1", "d_sv1", "d_sv2", "F1"])
    L.clear("zone_D2", 6.6, 4.2, 9.6, 7.8, "large door, carts pass")
    L.beat("b1", "airlock", "calm", 1, 8).beat("b2", "lab", "combat", 7, 50).beat("b3", "bay", "calm", 2, 15)
    L.light("la", 4, 3, 3.6, 220).light("lb", 4, 10, 3.6, 220).light("lc", 14, 6, 4.6, 350).light("ld", -3.5, 6.5, 2.7, 90)
    L.cam("CAM_A", -5.8, 6.5, (6, 6.4, 1.3)).cam("CAM_B", 9.2, 2.2, (19, 10, 1.2))
    d = clutter(L.d, "lab", 30, "cluster", 17, [(0, 6.5, 2.0), (8, 6, 2.6), (4, 6.5, 2.3), (2, 12, 1.3), (6.5, 12, 1.3), (2.6, 2.6, 1.4), (5.4, 9.9, 1.4), (6.9, 1.2, 1.1), (6.9, 2.6, 0.9)],
                size=(0.12, 0.24), gap=0.26, spread=0.24, margin=0.3)
    return transform(d, 0, DX1, DY1)


def _at1(x, y):
    return [round(x + DX1, 3), round(y + DY1, 3)]


def _even1(d):
    e = transform(d, 0, -DX1, -DY1)
    clutter(e, "lab", 30, "even", 5, [(4, 6.5, 1.8), (2.6, 2.6, 1.2), (5.4, 9.9, 1.2), (6.9, 1.2, 0.9)], size=(0.12, 0.24), margin=0.3)
    d["props"] = transform(e, 0, DX1, DY1)["props"]


H1 = [
    ("door_narrow", lambda d: put(d, "d_store", width=0.62), {"DOOR_NARROW"}, "d_store"),
    ("route_blocked", lambda d: [new(d, "props", id=f"pal{i}", at=_at1(8.9, 4.45 + 1.02 * i), size=[1.0, 1.0, 1.3], role="fixture") for i in range(4)] and new(d, "blocks", id="fallen", at=_at1(10, 13.25), size=[0.6, 2.2, 2.4]),
     {"ROUTE_BLOCKED", "DOOR_BLOCKED"}, ("G", DX1 + 8.6, DY1 + 6, 2.6)),
    ("landmark_hidden", lambda d: new(d, "blocks", id="cabinet", at=_at1(1.95, 6.5), size=[0.6, 3.6, 2.8]), {"LANDMARK_HIDDEN"}, "N1"),
    ("dead_end", lambda d: _untag(d, "store", "r_store"), {"DEAD_END"}, ("G", DX1 + 2.5, DY1 + 14, 4)),
    ("spawn_seen", lambda d: put(d, "E2", at=_at1(2.3, 6.1)), {"SPAWN_SEEN"}, "S1"),
    ("sight_long", lambda d: put(d, "centrifuge", at=_at1(4, 10)), {"SIGHT_LONG"}, ("G", DX1 + 6.5, DY1 + 6.5, 3)),
    ("unreachable", lambda d: drop(d, "d_store"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "store"),
    ("path_time", lambda d: put(d, "main", time_s=4.6), {"PATH_TIME"}, "main"),
    ("clutter_even", _even1, {"CLUTTER_EVEN"}, "lab"),
    ("clear_zone", lambda d: new(d, "props", id="cart", at=_at1(7.1, 5.2), size=[0.9, 0.6, 1.0], role="fixture"), {"IN_CLEAR_ZONE", "DOOR_ZONE"}, "cart"),
    ("cover_band", lambda d: put(d, "bench1", size=[2.4, 0.8, 0.7]), {"COVER_HEIGHT"}, "bench1"),
]


# ------------------------------------------------------------------ 2. metro station: concourse above, platform below, stairs and a long ramp
def metro():
    L = Level("h2_metro", limits=dict(sight_max=52, cover_gap=10), wall=0.3).floor("P", 0, 4).floor("C", 4.4, 3.6)
    L.f = "P"
    L.room("platform", 0, 0, 48, 14, "combat").room("tunnel", 48, 3, 60, 9, "exit", height=3.2).room("plant", -8, 4, 0, 10, "reward", height=3)
    L.door("d_tun", 48, 6, 2.0, 2.4).door("d_plant", 0, 7, 1.2)
    for i, x in enumerate((20, 26, 32, 38)):
        L.box("blocks", f"pl{i}", x, 5, 0.7, 0.7, 4).box("blocks", f"pr{i}", x, 9.4, 0.7, 0.7, 4)
    L.box("landmarks", "board", 35, 7.2, 0.4, 3.0, 3.4)
    L.box("cover", "k1", 43.6, 6, 1.4, 3.4, 2.4).box("cover", "k2", 29, 7.2, 1.2, 2.4, 1.1).box("cover", "k3", 23, 3.2, 2.4, 0.9, 1.1).box("cover", "k4", 22.6, 7.2, 1.0, 2.4, 1.1)
    L.box("cover", "k5", 35, 2.4, 2.4, 0.9, 1.1).box("cover", "k6", 41, 2.2, 0.9, 2.4, 1.1).box("cover", "k7", 6, 3, 2.4, 0.9, 1.1).box("cover", "k8", 3.2, 6.8, 0.9, 2.8, 2.4)
    L.spawn("e1", 42, 9.6, 180, "enemy").spawn("e2", 32, 12.4, 200, "enemy").goal("g_out", 57, 6, "exit").goal("r_plant", -6.6, 5.2, "reward")
    L.node("n_plat", 17.2, 7)
    L.light("p1", 12, 7, 3.7, 300).light("p2", 24, 7, 3.7, 300).light("p3", 38, 7, 3.7, 300)
    L.cam("CAM_P", 17.2, 6.6, (46, 6, 1.5))
    L.f = "C"
    L.room("street", -12, -1, -2, 9, "start").room("tickets", -2, -2, 22, 14, "hub").room("ramps", 22, 9.4, 46.4, 13.6, "corridor").room("staff", 8, 14, 16, 19, "reward", height=2.8)
    L.door("d_street", -2, 4, 2.4, 2.6).door("d_ramp", 22, 11.5, 2.2, 2.6).door("d_staff", 12, 14, 1.1)
    L.box("landmarks", "clock", 4.5, 11, 1.0, 1.0, 3.3).box("props", "booth", 19, 3, 2.4, 5, 2.6, role="fixture")
    L.spawn("s1", -10, 2, 0).spawn("e3", 14.6, -0.6, 170, "enemy").goal("r_staff", 9.4, 17.6, "reward").node("n1", -0.4, 4.2)
    L.link("st1", "stairs", ("P", 16.2, 7), ("C", 8.9, 7), 2.4).link("rp1", "ramp", ("P", 44.6, 11.5), ("C", 23.8, 11.5), 3.0)
    L.path("main", "critical", ["s1", "d_street", "n1", "st1", "n_plat", "d_tun", "g_out"], 19).path("step_free", "optional", ["n1", "d_ramp", "rp1", "d_tun"])
    L.beat("b1", "tickets", "explore", 2, 25).beat("b2", "platform", "combat", 8, 90)
    L.light("c1", 4, 4, 3.4, 250).light("c2", 16, 10, 3.4, 250)
    L.cam("CAM_C", -1.0, 4.2, (14, 8, 1.2))
    return clutter(L.d, "platform", 36, "cluster", 9, [(16.2, 7, 2.6), (12.5, 7, 4.2), (34, 11.5, 11.5), (48, 6, 2.6), (0, 7, 1.6), (3.2, 6.8, 2.0), (43.6, 6, 2.6), (6, 3, 1.8), (23, 3.2, 1.8), (35, 2.4, 1.8), (41, 2.2, 1.8),
                                                       (26, 7, 1.6), (29, 7.2, 1.6), (22.6, 7.2, 1.6), (19, 7, 2.0)])


H2 = [
    ("stairs_steep", lambda d: put(d, "st1", **{"from": ["P", 13.0, 7]}), {"STAIR_STEEP", "STAIR_RISE"}, "st1"),
    ("ramp_steep", lambda d: put(d, "rp1", **{"from": ["P", 28.0, 11.5]}), {"STAIR_STEEP", "RAMP_STEEP"}, "rp1"),
    ("door_narrow", lambda d: put(d, "d_staff", width=0.7), {"DOOR_NARROW"}, "d_staff"),
    ("route_blocked", lambda d: [new(d, "props", id=f"cart{i}", floor="P", at=[52, 3.75 + 1.1 * i], size=[1.4, 1.08, 1.2], role="fixture") for i in range(5)], {"ROUTE_BLOCKED"}, ("P", 52, 6, 3.2)),
    ("landmark_hidden", lambda d: put(d, "clock", at=[14.6, 17.8], size=[0.6, 0.6, 1.2]), {"LANDMARK_HIDDEN"}, "n1"),
    ("dead_end", lambda d: _untag(d, "plant", "r_plant"), {"DEAD_END"}, ("P", -4, 7, 4.5)),
    ("spawn_seen", lambda d: put(d, "e3", at=[12, 9.6]), {"SPAWN_SEEN"}, "s1"),
    ("cover_far", lambda d: drop(d, "k2", "k3", "k4", "k5", "k6", *[f"p{s}{i}" for s in "lr" for i in range(4)], "board"), {"COVER_FAR"}, "platform"),
    ("sight_long", lambda d: drop(d, "k1", "k2", "k4", "board"), {"SIGHT_LONG"}, ("P", 29, 6, 7)),
    ("unreachable", lambda d: drop(d, "d_staff"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "staff"),
    ("path_time", lambda d: put(d, "main", time_s=33), {"PATH_TIME"}, "main"),
    ("clutter_even", lambda d: clutter(d, "platform", 36, "even", 4, [(12.5, 7, 3.6), (43.6, 6, 1.8)]), {"CLUTTER_EVEN"}, "platform"),
    ("floor_clash", lambda d: put(d, "platform", height=5.2), {"FLOOR_CLASH"}, ("platform", "tickets")),
]


# ------------------------------------------------------------------ 3. village: irregular outline, turned houses, a barn, a walled orchard
def _turned(cx, cy, w, h, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [[round(cx + c * x - s * y, 4), round(cy + s * x + c * y, 4)] for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]


def village():
    L = Level("h3_village", dict(speed=4.5), dict(sight_max=72.5, cover_gap=11), wall=0.3).floor("T", 0, 3)
    L.poly("green", [(-34, -22), (6, -27), (22, -20), (34, -24), (38, 2), (30, 6), (-30, 6), (-38, -4)], "explore", ceiling=False, open_to=["field"])
    L.poly("field", [(-30, 6), (30, 6), (36, 26), (8, 34), (-20, 30), (-34, 18)], "combat", ceiling=False, open_to=["green"])
    L.poly("barn", _turned(14, -9, 12, 8, 23), "reward", height=4)
    L.door("d_barn1", 14 - 4 * math.sin(math.radians(23)) * -1 * -1, -9 + 4 * math.cos(math.radians(23)), 2.2, 2.6)
    L.door("d_barn2", 14 - 6 * math.cos(math.radians(23)), -9 - 6 * math.sin(math.radians(23)), 1.4)
    for i, (x, y, w, h, a, z) in enumerate([(-18, -12, 11, 8, 23, 6), (-4, -19, 8, 7, -12, 5.5), (-3.5, -4, 9, 6, 40, 6), (27, -5, 7, 10, 12, 5), (-27, 4, 8, 7, -20, 5), (12, 12, 9, 7, 30, 5.5), (-8, 15, 10, 6, -25, 5),
                                            (-34.4, -8, 4, 5, 15, 4), (-31, -16.5, 3, 5, 10, 4), (7, -21.4, 5, 3, 20, 4), (33, -17, 5, 6, 8, 4), (21, 3.6, 6, 4, -8, 4), (1.5, 9.5, 4, 4, 10, 3.5), (-10.0, 4.6, 4, 4, 35, 3)]):
        L.box("blocks", f"h{i}", x, y, w, h, z, yaw=a)
    L.box("landmarks", "mill", 4, 27, 6, 6, 21)
    L.wall("or1", (24, 15), (29, 9.5), height=2.2).wall("or2", (24, 15), (27.5, 22), height=2.2).wall("or3", (27.5, 22), (34.2, 20), height=2.2)
    for i, (x, y, a, b, h, w) in enumerate([(-24, 14, 2.6, 0.7, 1.1, 10), (-20, 20, 0.7, 2.6, 1.1, 0), (-13, 23, 2.6, 0.7, 1.1, -20), (-5, 24, 0.8, 2.6, 1.2, 15), (1, 19, 2.6, 0.7, 1.1, 0), (17, 21, 2.6, 0.7, 1.1, 25),
                                            (10, 21, 0.7, 2.6, 1.1, 0), (20, 27, 2.6, 0.7, 1.1, -10), (-3.6, 8.6, 0.7, 2.6, 1.1, 0)]):
        L.box("cover", f"c{i}", x, y, a, b, h, yaw=w)
    L.spawn("s1", -30, -19.5, 60).spawn("w1", 24, 25, 200, "enemy").spawn("w2", 8, 23.5, 220, "enemy").spawn("w3", -12, 26.5, 270, "enemy")
    L.goal("g_mill", 9.6, 30, "objective").goal("r_barn", 16.5, -9.6, "reward").goal("r_orch", 28.6, 15.6, "reward")
    L.node("n_cross", -13, -6).node("n_gate", -16.8, 7.4)
    L.path("main", "critical", ["s1", "n_cross", "n_gate", "c2", "g_mill"], 18.5).path("barn", "optional", ["n_cross", "d_barn2", "r_barn", "d_barn1"])
    L.beat("b1", "green", "explore", 2, 40).beat("b2", "field", "combat", 7, 120)
    L.light("sun", 0, 0, 40, 3, 5200, "sun", yaw=120, pitch=-40)
    L.cam("CAM_1", -30, -19.5, (4, 27, 14)).cam("CAM_2", -16.8, 7.4, (4, 27, 6))
    return clutter(L.d, "field", 44, "cluster", 13, [(12, 12, 7.5), (-8, 15, 7), (4, 27, 5.5), (-27, 4, 6.5), (21, 3.6, 4.5), (1.5, 9.5, 4), (-3.6, 8.6, 2), (28, 15.5, 7), (-17, 8, 3.5), (-15, 18, 2.5), (-5, 29, 1.0)])


KEEP3 = [(12, 12, 6), (-8, 15, 6), (4, 27, 4.6), (-27, 4, 5.6), (21, 3.6, 4), (1.5, 9.5, 3.2)]
H3 = [
    ("route_blocked", lambda d: (new(d, "walls", id="fence", a=[-34.6, 6.4], b=[31, 6.4], thickness=0.3, height=2),), {"ROUTE_BLOCKED"}, ("T", -16, 6.4, 6)),
    ("landmark_hidden", lambda d: put(d, "mill", size=[3, 3, 2.4], at=[17, 15.5]), {"LANDMARK_HIDDEN"}, "n_cross"),
    ("dead_end", lambda d: _untag(d, "barn", "r_barn") or drop(d, "d_barn1"), {"DEAD_END"}, ("T", 14, -9, 7)),
    ("orchard_empty", lambda d: drop(d, "r_orch"), {"DEAD_END"}, ("T", 28, 16, 6)),
    ("spawn_seen", lambda d: put(d, "w3", at=[-24, -19.2]), {"SPAWN_SEEN"}, "s1"),
    ("cover_far", lambda d: drop(d, *[f"c{i}" for i in (0, 1, 3, 4, 5, 6, 7, 8)], "h6") or put(d, "c2", at=[-26, 20]), {"COVER_FAR"}, "field"),
    ("sight_long", lambda d: drop(d, "h5", "h6", "h4", "h11", "h12", "or1", "or2", "or3"), {"SIGHT_LONG"}, ("T", 0, 14, 12)),
    ("unreachable", lambda d: drop(d, "d_barn1", "d_barn2"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "barn"),
    ("path_time", lambda d: put(d, "main", time_s=11), {"PATH_TIME"}, "main"),
    ("clutter_even", lambda d: clutter(d, "field", 44, "even", 7, KEEP3), {"CLUTTER_EVEN"}, "field"),
    ("door_narrow", lambda d: put(d, "d_barn2", width=0.55), {"DOOR_NARROW"}, "d_barn2"),
]


# ------------------------------------------------------------------ 4. two bases with halls around a court, turned by 31 degrees
ROT4 = 31.0


def bases():
    L = Level("h4_bases", dict(speed=5, sprint=7), dict(sight_max=42, cover_gap=10), mode="mp", wall=0.3).floor("F", 0, 4)
    L.room("court", -12, -11, 12, 11, "combat", height=6)
    for s, t in ((1, "b"), (-1, "a")):
        def rc(x0, y0, x1, y1, s=s):
            return [min(s * x0, s * x1), min(s * y0, s * y1), max(s * x0, s * x1), max(s * y0, s * y1)]
        yaw = 180 if s > 0 else 0
        L.add("rooms", "base_" + t, rect=rc(20, -8, 32, 8), use="start").add("rooms", "hall_" + t, rect=rc(12, 2, 20, 8), use="corridor", height=3.4)
        L.add("rooms", "low_" + t, rect=rc(12, -8, 20, -3), use="corridor", height=3.4).add("rooms", "side_" + t, rect=rc(-12, 11, 16, 16), use="corridor", height=3.4)
        L.add("rooms", "up_" + t, rect=rc(16, 8, 24, 16), use="room", height=3.4)
        for n, x, y, w in (("ha1", 20, 5, 1.8), ("ha2", 12, 5, 1.8), ("lo1", 20, -5.5, 1.6), ("lo2", 12, -5.5, 1.6), ("up1", 22, 8, 1.6), ("up2", 16, 13.5, 1.6), ("sd1", -6, 11, 1.8), ("sd2", 8, 11, 1.8)):
            L.door(f"{n}_{t}", s * x, s * y, w)
        L.add("walls", "scr_" + t, a=[s * 23.4, s * 2.8], b=[s * 23.4, s * 7.2], thickness=0.3, height=4).add("walls", "scl_" + t, a=[s * 23.4, s * -7.2], b=[s * 23.4, s * -3.6], thickness=0.3, height=4)
        for i, (x, y, a, b, h) in enumerate([(5, 5.2, 0.8, 2.6, 2.2), (7, -3.5, 0.8, 2.4, 1.1), (1.4, 8.7, 0.8, 2.4, 2.2), (9.4, 1.2, 0.8, 1.8, 1.1)]):
            L.box("cover", f"c{i}_{t}", s * x, s * y, a, b, h)
        L.spawn(f"{t}1", s * 29.5, s * 3, yaw, t).spawn(f"{t}2", s * 29.5, s * -3, yaw, t)
        L.node("n_" + t, s * 11, s * 5)
    L.box("landmarks", "obelisk", 0, 0, 2.4, 2.4, 5.6).goal("core_n", 0, 9.6, "objective").goal("core_s", 0, -9.6, "objective")
    L.path("lane_hi", "critical", ["a1", "lo1_a", "lo2_a", "core_n", "ha2_b", "ha1_b", "b1"], 13.5)
    L.path("lane_lo", "critical", ["a2", "ha1_a", "ha2_a", "core_s", "lo2_b", "lo1_b", "b2"], 13.5)
    L.light("m", 0, 5, 5.6, 600).light("m2", 0, -5, 5.6, 600)
    L.cam("CAM_M", -10.5, -5, (0, 0, 2))
    return transform(L.d, ROT4, -40, 75)


def _p4(x, y):
    c, s = math.cos(math.radians(ROT4)), math.sin(math.radians(ROT4))
    return [round(c * x - s * y - 40, 4), round(s * x + c * y + 75, 4)]


H4 = [
    ("spawn_seen", lambda d: drop(d, "scr_b", "scr_a", "scl_a", "scl_b", "c0_a", "c0_b") or [put(d, i, at=_p4(s * 27.5, s * y)) for i, s, y in (("b1", 1, 5.2), ("a1", -1, 5.2), ("b2", 1, -5.4), ("a2", -1, -5.4))], {"SPAWN_SEEN"}, ("a1", "b1", "a2", "b2")),
    ("door_narrow", lambda d: put(d, "up2_b", width=0.66), {"DOOR_NARROW"}, "up2_b"),
    ("route_blocked", lambda d: new(d, "blocks", id="roof", at=_p4(26, 0), size=[1.0, 15.7, 2.6], yaw=ROT4), {"ROUTE_BLOCKED"}, ("F", *_p4(26, 0), 6)),
    ("landmark_hidden", lambda d: [new(d, "blocks", id="tarp" + t, at=_p4(s * 8.7, s * 5.2), size=[0.5, 7, 3.4], yaw=ROT4 - 20) for t, s in (("a", -1), ("b", 1))], {"LANDMARK_HIDDEN"}, ("n_a", "n_b")),
    ("sight_long", lambda d: drop(d, "obelisk", "scr_a", "scr_b", "scl_a", "scl_b", "c0_a", "c0_b", "c2_a", "c2_b"), {"SIGHT_LONG"}, ("F", *_p4(0, 0), 9)),
    ("path_time", lambda d: put(d, "lane_hi", time_s=8), {"PATH_TIME"}, "lane_hi"),
    ("cover_far", lambda d: drop(d, "obelisk", *[f"c{i}_{t}" for i in range(4) for t in "ab"]), {"COVER_FAR"}, "court"),
    ("team_time", lambda d: (put(d, "b1", at=_p4(16, 3.4)), put(d, "b2", at=_p4(16, -4.4))), {"TEAM_TIME", "SPAWN_SEEN"}, ("core_n", "core_s", "b1", "b2")),
    ("unreachable", lambda d: put(d, "lo1_b", state="locked") or put(d, "lo2_b", state="locked"), {"UNREACHABLE", "ROOM_NO_DOOR", "KEY_MISSING", "ROUTE_BLOCKED"}, ("low_b", "lo1_b", "lo2_b", "lane_lo")),
]


# ------------------------------------------------------------------ 5. watch tower: three storeys, centimetres, turned by -17 degrees
ROT5, OX, OY = -17.0, 40.0, 12.0


def tower():
    L = Level("h5_tower", dict(width=0.9, height=1.9, eye=1.75, crouch_eye=1.1, speed=3.2, sprint=5.2, step=0.35), dict(sight_max=20, cover_gap=9), wall=0.4)
    L.floor("A", 0, 3.2).floor("B", 3.6, 3.2).floor("D", 7.2, 3.0)
    L.f = "A"
    L.room("gate", 0, 0, 7, 6, "start").room("guard", 7, 0, 16, 10, "combat").room("cellar", 0, 6, 7, 10, "reward").room("foot", 0, 10, 16, 14, "corridor")
    L.door("a1", 7, 3, 1.4).door("a2", 3.5, 6, 1.2).door("a3", 12, 10, 1.4)
    L.box("landmarks", "brazier", 11.5, 5, 1.2, 1.2, 2.3).box("cover", "table", 9.6, 7.4, 2.0, 0.9, 1.0).box("cover", "rack", 14.4, 3.2, 0.7, 2.2, 2.1).box("cover", "barrel", 13.6, 7.6, 1.0, 1.0, 1.1)
    L.spawn("hero", 1.6, 3, 0).spawn("grunt", 14.6, 8.8, 230, "enemy").goal("coin", 5.6, 8.9, "reward").node("na", 6.0, 3.0)
    L.link("up1", "stairs", ("A", 9.6, 12.2), ("B", 3.6, 12.2), 1.5)
    L.light("la", 11, 5, 3.0, 150).light("lb", 3, 3, 3.0, 80)
    L.cam("CAM_G", 1.2, 3.0, (11, 4, 1.4))
    L.f = "B"
    L.room("ring", 0, 6, 16, 14, "corridor").room("books", 0, 0, 9, 6, "explore").room("cell", 9, 0, 16, 6, "reward")
    L.door("b1", 3, 6, 1.3).door("b2", 13, 6, 1.2)
    L.box("landmarks", "globe", 2.0, 8.4, 1.0, 1.0, 2.2).box("props", "shelf", 5, 0.7, 6, 0.8, 2.2, role="fixture").goal("relic", 14.6, 1.4, "reward").node("nb", 2.4, 11.6)
    L.link("up2", "stairs", ("B", 6.4, 7.9), ("D", 12.4, 7.9), 1.4)
    L.light("lc", 8, 10, 3.0, 150)
    L.f = "D"
    L.room("top", 0, 4, 16, 14, "exit", ceiling=False).goal("beacon", 2.5, 11.5, "objective").box("landmarks", "mast", 8, 11.6, 0.8, 0.8, 6).node("nd", 13.4, 9.6)
    L.path("climb", "critical", ["hero", "a1", "na", "a3", "up1", "nb", "up2", "nd", "beacon"], 19).path("cell", "optional", ["nb", "b2", "relic"])
    L.beat("b_1", "guard", "combat", 6, 45).beat("b_2", "ring", "calm", 2, 20).beat("b_3", "top", "story", 5, 40)
    d = clutter(L.d, "books", 24, "cluster", 4, [(3, 6, 1.5), (5, 0.7, 1.6), (2.5, 0.7, 1.6), (7.5, 0.7, 1.6)], size=(0.12, 0.24), gap=0.26, spread=0.24, margin=0.32)
    d["paths"][0]["via"] = ["hero", "na", "a1", "a3", "up1", "nb", "up2", "nd", "beacon"]
    return transform(d, ROT5, OX * 100, OY * 100, scale=100, units="cm")


def _p5(x, y):
    c, s = math.cos(math.radians(ROT5)), math.sin(math.radians(ROT5))
    return [round((c * x - s * y + OX) * 100, 2), round((s * x + c * y + OY) * 100, 2)]


def _even5(d):
    base = Level("tmp").floor("B", 3.6, 3.2).room("books", 0, 0, 9, 6).d
    clutter(base, "books", 24, "even", 6, [(5, 0.7, 0.8), (2.5, 0.7, 0.8), (7.5, 0.7, 0.8)], size=(0.12, 0.24), margin=0.32)
    keep = [p for p in d["props"] if p.get("room") != "books"]
    d["props"] = keep + transform(base, ROT5, OX * 100, OY * 100, scale=100)["props"]


H5 = [
    ("stairs_steep", lambda d: put(d, "up2", **{"from": ["B", *_p5(9.6, 7.9)]}), {"STAIR_STEEP", "STAIR_RISE"}, "up2"),
    ("door_narrow", lambda d: put(d, "b2", width=80), {"DOOR_NARROW"}, "b2"),
    ("route_blocked", lambda d: [new(d, "props", id=f"rub{i}", floor="A", at=_p5(11.05 + 0.95 * i, 9.1), size=[94, 90, 130], yaw=ROT5, role="fixture") for i in range(3)], {"ROUTE_BLOCKED", "DOOR_BLOCKED"}, ("A", *_p5(12, 9.4), 260)),
    ("landmark_hidden", lambda d: put(d, "globe", at=_p5(1.4, 1.6)), {"LANDMARK_HIDDEN"}, "nb"),
    ("dead_end", lambda d: _untag(d, "cellar", "coin"), {"DEAD_END"}, ("A", *_p5(3.5, 8), 350)),
    ("spawn_seen", lambda d: put(d, "grunt", at=_p5(9.4, 3.4)), {"SPAWN_SEEN"}, "hero"),
    ("unreachable", lambda d: drop(d, "b1"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "books"),
    ("path_time", lambda d: put(d, "climb", time_s=11), {"PATH_TIME"}, "climb"),
    ("clutter_even", _even5, {"CLUTTER_EVEN"}, "books"),
    ("door_adrift", lambda d: put(d, "a2", at=_p5(3.5, 7.2)), {"DOOR_NO_WALL"}, "a2"),
    ("overlap", lambda d: put(d, "cellar", poly=[_p5(0, 6), _p5(8.6, 6), _p5(8.6, 10), _p5(0, 10)]), {"ROOM_OVERLAP"}, ("cellar", "guard")),
    ("low_headroom", lambda d: put(d, "a3", height=180), {"DOOR_LOW"}, "a3"),
]

A3 = {"mouth": {"orchard_empty": ((28.8, 9.5), (31.4, 9.5), (28.5, 16))}}       # closing this gap seals the pocket
LEVELS = {"h1_lab": (lab, H1, {}), "h2_metro": (metro, H2, {}), "h3_village": (village, H3, A3), "h4_bases": (bases, H4, {}), "h5_tower": (tower, H5, {})}
