"""Development levels of the level bench (tune on these only). LEVELS[name] = (build() -> clean level, [Fault, ...], known answers).

Fault = (kind, change(level), finding codes that count, where): where = id, tuple of ids, or (floor, x, y, radius in metres).
"""
from _lv import Level, clutter, drop, get, new, put

SMALL = dict(width=0.7, speed=2.5, sprint=4.5)


# ------------------------------------------------------------------ 1. linear station: corridor, combat lab, flank loop
def station():
    L = Level("d1_station", limits=dict(sight_max=36.5, cover_gap=9)).floor("F0", 0, 3.2)
    L.room("start", 0, 0, 6, 6, "start").room("hall", 6, 1.5, 18, 4.5, "corridor").room("store", 10, 4.5, 15, 9, "reward")
    L.room("flank", 15, 4.5, 18, 9, "corridor").room("lab", 18, -5, 32, 9, "combat", height=4.2).room("tail", 32, 0, 52, 5, "exit")
    L.door("d_start", 6, 3, 1.2).door("d_lab", 18, 3, 1.8, 2.4).door("d_store", 12.5, 4.5, 1.1).door("d_fl1", 16.5, 4.5, 1.2)
    L.door("d_fl2", 18, 7.5, 1.2).door("d_exit", 32, 2.5, 1.4).win("w1", 12, 1.5, 2.0, 1.2, 1.0)
    L.box("landmarks", "reactor", 25, 2.7, 1.6, 2.4, 3.6)
    L.box("cover", "c1", 21, 0.6, 2, 0.6, 1.1).box("cover", "c2", 21.8, 6.2, 0.6, 2, 1.1).box("cover", "c3", 25, -1.8, 1.2, 1.2, 2.2)
    L.box("cover", "c4", 28.8, 5.4, 2, 0.6, 1.1).box("cover", "c5", 29, -1.2, 0.6, 2, 1.1).box("cover", "c6", 25, 7.6, 1.2, 1.2, 2.2)
    L.spawn("s1", 1.5, 3, 0).spawn("e1", 30.6, -3.6, 160, "enemy").spawn("e2", 30, 7.6, 200, "enemy")
    L.goal("g_exit", 50, 2.5, "exit").goal("r1", 12.5, 7.6, "reward")
    L.node("n1", 14.5, 3).node("n2", 19.6, 3)
    L.path("crit", "critical", ["s1", "d_start", "n1", "d_lab", "n2", "d_exit", "g_exit"], 13).path("side", "flank", ["n1", "d_fl1", "d_fl2", "d_exit"])
    L.clear("z_lab", 18.2, 2.0, 20.2, 4.0, "door swing and first look")
    L.beat("b1", "hall", "calm", 2, 10).beat("b2", "lab", "combat", 7, 60).beat("b3", "tail", "calm", 2, 15)
    L.light("l1", 3, 3, 2.9, 150).light("l2", 12, 3, 2.9, 150).light("l3", 22, 2, 3.9, 400).light("l4", 29, 3, 3.9, 400).light("l5", 42, 2.5, 2.9, 200)
    L.cam("C1", 1.0, 3.0, (18, 3, 1.4)).cam("C2", 19.0, 3.0, (32, 2.5, 1.2)).cam("C3", 31.0, 2.5, (18, 3, 1.2))
    d = L.d
    return clutter(d, "lab", 28, "cluster", 3, [(18, 3, 2.4), (18, 7.5, 1.4), (32, 2.5, 1.8), (25, 2.7, 1.9), (21, 0.6, 1.4), (21.8, 6.2, 1.4), (25, -1.8, 1.2),
                                                (28.8, 5.4, 1.4), (29, -1.2, 1.4), (25, 7.6, 1.2), (30.6, -3.6, 0.8), (30, 7.6, 0.8)])


KEEP1 = [(18, 3, 1.0), (32, 2.5, 1.0), (25, 2.7, 1.7), (21, 0.6, 1.1), (21.8, 6.2, 1.1), (25, -1.8, 1.0), (28.8, 5.4, 1.1), (29, -1.2, 1.1), (25, 7.6, 1.0)]


def _crates(d, pts, s=0.9, h=1.4, lst="props", floor=None):
    for i, (x, y) in enumerate(pts):
        new(d, lst, id=f"x{i}", at=[x, y], size=[s, s, h], role="fixture", **({"floor": floor} if floor else {}))


def _untag(d, room, *goals):
    put(d, room, use="room")
    drop(d, *goals)


F1 = [
    ("door_narrow", lambda d: put(d, "d_lab", width=0.6), {"DOOR_NARROW"}, "d_lab"),
    ("route_blocked", lambda d: _crates(d, [(9, 2.15), (9, 3.05), (9, 3.95)]), {"ROUTE_BLOCKED"}, ("F0", 9, 3, 2.5)),
    ("landmark_hidden", lambda d: put(d, "d_lab", state="closed"), {"LANDMARK_HIDDEN"}, "n1"),
    ("dead_end", lambda d: _untag(d, "store", "r1"), {"DEAD_END"}, ("F0", 12.5, 7, 3.5)),
    ("spawn_seen", lambda d: put(d, "e1", at=[28, 4.1]), {"SPAWN_SEEN"}, "s1"),
    ("sight_long", lambda d: put(d, "reactor", at=[25, 5.2]), {"SIGHT_LONG"}, ("F0", 25, 3, 2.0)),
    ("unreachable", lambda d: drop(d, "d_store"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "store"),
    ("path_time", lambda d: put(d, "crit", time_s=8), {"PATH_TIME"}, "crit"),
    ("clutter_even", lambda d: clutter(d, "lab", 28, "even", 5, KEEP1), {"CLUTTER_EVEN"}, "lab"),
    ("clear_zone", lambda d: new(d, "props", id="bin", at=[19.2, 3.4], size=[0.5, 0.5, 0.8], role="fixture"), {"IN_CLEAR_ZONE", "DOOR_ZONE"}, "bin"),
    ("door_adrift", lambda d: put(d, "d_exit", at=[33.1, 2.5]), {"DOOR_NO_WALL"}, "d_exit"),
]
A1 = dict(loops=1, bridges=["d_start", "d_exit", "d_store"])


# ------------------------------------------------------------------ 2. arena with a baffle, side gallery, armoury
def arena():
    L = Level("d2_arena", limits=dict(sight_max=40, cover_gap=9)).floor("F0", 0, 6)
    L.room("entry", 0, 8, 6, 14, "start", height=4).room("arena", 6, 0, 34, 22, "combat").room("gallery", 6, 22, 34, 25, "corridor", height=4)
    L.room("out", 34, 8, 40, 14, "exit", height=4).room("armory", 13, -7, 23, 0, "reward", height=4)
    L.door("d_in", 6, 11, 2, 2.6).door("d_out", 34, 11, 2, 2.6).door("d_n1", 9, 22, 1.4).door("d_n2", 31, 22, 1.4).door("d_arm", 18, 0, 1.2)
    L.wall("baffle", [9, 9], [9, 13], thickness=0.3, height=3)
    L.box("landmarks", "statue", 20, 11, 2, 2, 5)
    for i, (x, y, a, b, h) in enumerate([(13, 6, 2.4, 0.8, 1.1), (13, 16, 2.4, 0.8, 1.1), (16.5, 11, 0.8, 2.4, 1.1), (20, 5, 1.4, 1.4, 2.2), (20, 17, 1.4, 1.4, 2.2),
                                         (24, 11, 0.8, 2.4, 1.1), (27, 6, 2.4, 0.8, 1.1), (27, 16, 2.4, 0.8, 1.1), (30.5, 11, 0.8, 2.4, 1.1)]):
        L.box("cover", f"c{i + 1}", x, y, a, b, h)
    L.spawn("s1", 2, 11, 0).spawn("e1", 31, 5.5, 150, "enemy").spawn("e2", 31, 18.5, 210, "enemy").spawn("e3", 24, 20, 230, "enemy")
    L.goal("g_exit", 38, 11, "exit").goal("r1", 18, -5.4, "reward")
    L.node("n1", 7.6, 8)
    L.path("crit", "critical", ["s1", "d_in", "n1", "d_out", "g_exit"], 10.5).path("north", "flank", ["d_in", "d_n1", "d_n2", "d_out"])
    L.beat("b1", "arena", "combat", 8, 90).beat("b2", "out", "calm", 1, 20)
    L.light("l1", 13, 11, 5.6, 700).light("l2", 27, 11, 5.6, 700).light("l3", 3, 11, 3.6, 200)
    L.cam("C1", 7.4, 4.0, (30, 14, 1.2))
    return clutter(L.d, "armory", 24, "cluster", 11, [(18, 0, 1.6), (18, -5.4, 0.8)])


F2 = [
    ("door_narrow", lambda d: put(d, "d_arm", width=0.55), {"DOOR_NARROW"}, "d_arm"),
    ("route_blocked", lambda d: _crates(d, [(36.4, 8.7), (36.4, 9.7), (36.4, 10.7), (36.4, 11.7), (36.4, 12.6), (36.4, 13.4)], 1.0), {"ROUTE_BLOCKED"}, ("F0", 36.4, 11, 3)),
    ("landmark_hidden", lambda d: new(d, "blocks", id="stack", at=[11.4, 8.6], size=[1.2, 5.0, 5.8]), {"LANDMARK_HIDDEN"}, "n1"),
    ("dead_end", lambda d: _untag(d, "armory", "r1"), {"DEAD_END"}, ("F0", 18, -4, 4.5)),
    ("spawn_seen", lambda d: drop(d, "baffle"), {"SPAWN_SEEN"}, "s1"),
    ("cover_far", lambda d: drop(d, "c3", "c4", "c5", "c6", "c7", "c8", "c9", "statue"), {"COVER_FAR"}, "arena"),
    ("unreachable", lambda d: put(d, "d_arm", state="locked"), {"UNREACHABLE", "ROOM_NO_DOOR", "KEY_MISSING"}, ("armory", "d_arm")),
    ("path_time", lambda d: put(d, "crit", time_s=17), {"PATH_TIME"}, "crit"),
    ("clutter_even", lambda d: clutter(d, "armory", 24, "even", 2, [(18, 0, 0.5)]), {"CLUTTER_EVEN"}, "armory"),
    ("cover_band", lambda d: put(d, "c6", size=[0.8, 2.4, 1.5]), {"COVER_HEIGHT"}, "c6"),
    ("overlap", lambda d: put(d, "out", rect=[31, 8, 40, 14]), {"ROOM_OVERLAP"}, ("out", "arena")),
]
A2 = dict(loops=1, bridges=["d_in", "d_out", "d_arm"])


# ------------------------------------------------------------------ 3. two-floor house
def house():
    L = Level("d3_house", SMALL, dict(sight_max=16), wall=0.2)
    L.floor("F1", 3.1, 2.7).floor("F0", 0, 2.8)
    L.d["floors"].reverse()
    L.room("hall", 0, 0, 4, 9, "start").room("living", 4, 0, 11, 6, "explore").room("kitchen", 4, 6, 11, 11, "explore").room("pantry", 0, 9, 4, 11, "reward")
    L.door("d_liv", 4, 1.6, 1.3).door("d_kh", 4, 7.2, 1.1).door("d_kit", 8, 6, 1.2).door("d_pan", 2.8, 9, 1.0)
    L.win("w1", 11, 3, 1.8).win("w2", 11, 8.5, 1.4).win("w3", 7.5, 0, 2.0)
    L.box("landmarks", "clock", 3.55, 8.45, 0.5, 0.5, 2.1)
    L.box("props", "sofa", 10.2, 3, 0.9, 2.2, 0.8, role="fixture").box("props", "table", 7.2, 2.6, 1.6, 0.9, 0.75, role="fixture")
    L.box("props", "counter", 10.5, 8.5, 0.7, 4.2, 0.9, role="fixture").box("props", "island", 7.4, 8.7, 1.8, 0.8, 0.9, role="fixture")
    L.spawn("s1", 2.8, 0.9, 90).goal("r_food", 0.7, 10.2, "reward").node("n_hall", 2.8, 2.3)
    L.link("st1", "stairs", ("F0", 1.0, 2.6), ("F1", 1.0, 7.5), 1.1)
    L.f = "F1"
    L.room("landing", 0, 2, 4, 11, "corridor").room("bath", 0, 0, 4, 2, "reward").room("bed", 4, 0, 11, 5.5, "explore").room("study", 4, 5.5, 11, 11, "exit")
    L.door("u_bath", 3, 2, 1.0).door("u_bed", 4, 4, 1.0).door("u_study", 4, 9, 1.1).door("u_bs", 8, 5.5, 1.0).win("w4", 11, 2.7, 1.6).win("w5", 11, 8, 1.6)
    L.box("landmarks", "lamp", 3.5, 10.4, 0.5, 0.5, 1.9)
    L.box("props", "bunk", 9.6, 2.5, 2.1, 1.6, 0.6, role="fixture").box("props", "desk", 10.4, 8, 0.8, 1.6, 0.75, role="fixture")
    L.goal("g_safe", 9.2, 9.6, "objective").goal("r_med", 0.8, 0.8, "reward").node("n_up", 1.7, 8.7)
    L.path("crit", "critical", ["s1", "n_hall", "st1", "n_up", "u_study", "g_safe"], 7.6)
    L.beat("b1", "hall", "calm", 2, 10).beat("b2", "study", "story", 4, 30)
    L.light("l1", 2, 4, 2.6, 60, floor="F0").light("l2", 7.5, 3, 2.6, 80, floor="F0").light("l3", 7.5, 8.5, 2.6, 80, floor="F0")
    L.light("l4", 2, 8, 2.5, 60).light("l5", 7.5, 8, 2.5, 80).light("l6", 7.5, 2.8, 2.5, 80)
    L.cam("C1", 2.8, 0.5, (2.4, 8, 1.2), floor="F0").cam("C2", 4.6, 0.6, (10, 5, 0.8), floor="F0").cam("C3", 1.7, 8.7, (9, 9.5, 1.0))
    return clutter(L.d, "living", 24, "cluster", 6, [(4, 1.6, 1.3), (8, 6, 1.3), (10.2, 3, 1.2), (7.2, 2.6, 1.0)], size=(0.1, 0.2), gap=0.24, spread=0.2, margin=0.25)


F3 = [
    ("stairs_steep", lambda d: put(d, "st1", **{"from": ["F0", 1.0, 5.2]}), {"STAIR_STEEP", "STAIR_RISE"}, "st1"),
    ("door_narrow", lambda d: put(d, "u_study", width=0.6), {"DOOR_NARROW"}, "u_study"),
    ("route_blocked", lambda d: _crates(d, [(0.55, 7.95), (1.5, 7.95), (2.45, 7.95), (3.4, 7.95)], 0.9, 1.2, floor="F1"), {"ROUTE_BLOCKED", "STAIR_BLOCKED"}, ("F1", 1.8, 8, 2.5)),
    ("landmark_hidden", lambda d: put(d, "clock", at=[9.6, 7.0]), {"LANDMARK_HIDDEN"}, "n_hall"),
    ("dead_end", lambda d: _untag(d, "pantry", "r_food"), {"DEAD_END"}, ("F0", 2, 10, 2.5)),
    ("unreachable", lambda d: drop(d, "u_bath"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "bath"),
    ("path_time", lambda d: put(d, "crit", time_s=4.4), {"PATH_TIME"}, "crit"),
    ("clutter_even", lambda d: clutter(d, "living", 24, "even", 8, [(10.2, 3, 0.9), (7.2, 2.6, 0.9)]), {"CLUTTER_EVEN"}, "living"),
    ("stair_wall", lambda d: put(d, "st1", **{"from": ["F0", 1.0, 5.3], "to": ["F1", 1.0, 10.6]}), {"STAIR_LAND", "STAIR_BLOCKED", "ROUTE_BLOCKED"}, "st1"),
]
A3 = dict(loops=2, bridges=["d_pan", "st1", "u_bath"])


# ------------------------------------------------------------------ 4. outdoor yard in two zones, blind alley, locked-in shed
def yard():
    L = Level("d4_yard", limits=dict(sight_max=58, cover_gap=9)).floor("F0", 0, 3)
    L.poly("south", [(0, 0), (58, 0), (64, 14), (64, 31), (0, 31)], "explore", ceiling=False, open_to=["north"])
    L.poly("north", [(0, 31), (64, 31), (64, 40), (40, 46), (0, 46)], "combat", ceiling=False, open_to=["south"])
    L.room("shed", 38, 6, 48, 13, "reward").door("d_shed", 43, 13, 1.4)
    L.add("blocks", "b1", rect=[6, 12, 24, 24], height=7).add("blocks", "b2", rect=[32, 20, 44, 30], height=5).add("blocks", "b6", rect=[0.1, 23.4, 6.6, 27], height=4)
    L.box("blocks", "b3", 18, 37, 12, 2.5, 2.6, yaw=15).box("blocks", "b4", 50, 22, 2.5, 12, 2.6).box("blocks", "b5", 30, 3.8, 8, 7.4, 3.2)
    L.add("blocks", "b7", rect=[9.8, 38.6, 12.2, 45.9], height=2.6).add("blocks", "b8", rect=[8, 23.5, 10, 36], height=3).add("blocks", "b9", rect=[53, 12.5, 55.4, 17.5], height=2.6)
    L.box("landmarks", "tower", 56, 24, 4, 4, 22)
    for i, (x, y, a, b, h) in enumerate([(33, 36, 2.4, 0.8, 1.1), (39, 40, 0.8, 2.4, 1.1), (44, 35, 1.4, 1.4, 2.2), (50, 39, 2.4, 0.8, 1.1), (55, 34, 0.8, 2.4, 1.1), (57, 41, 2.4, 0.8, 1.1)]):
        L.box("cover", f"c{i + 1}", x, y, a, b, h)
    L.spawn("s1", 3, 3, 45).spawn("e1", 46.5, 38, 180, "enemy").spawn("e2", 30, 41.5, 270, "enemy").spawn("e3", 57, 18, 180, "enemy")
    L.goal("g_exit", 60.5, 38, "exit").goal("r_alley", 2.5, 21.6, "reward").goal("r_shed", 40, 9, "reward")
    L.node("n1", 28, 10).node("n2", 28, 32.5).node("n3", 47, 36.5, "turn")
    L.path("crit", "critical", ["s1", "n1", "n2", "n3", "g_exit"], 22)
    L.beat("b1", "south", "explore", 3, 30).beat("b2", "north", "combat", 7, 80)
    L.light("sun", 0, 0, 40, 3, 5600, "sun", yaw=40, pitch=-45)
    L.cam("C1", 3, 3, (40, 30, 6)).cam("C2", 28, 31, (60, 38, 1.5))
    return clutter(L.d, "south", 40, "cluster", 21, [(15, 18, 11), (38, 25, 8), (50, 22, 6.5), (30, 3.8, 6), (43, 9.5, 7), (56, 24, 3.5), (54.2, 15, 3.4), (9, 29, 3), (3, 25.5, 3.6), (14, 6.5, 2), (28, 10, 2.5),
                                                      (28, 20, 3), (28, 15, 3), (28, 26, 3), (28, 30.5, 3.5), (21, 8, 2), (8, 5, 2), (3, 3, 2.5), (43, 15, 2)])


KEEP4 = [(54.2, 15, 2.8), (15, 18, 9), (38, 25, 6.5), (50, 22, 4), (30, 3.8, 5), (43, 9.5, 5.6), (56, 24, 2.8), (3, 25.5, 2.6)]
F4 = [
    ("sight_long", lambda d: drop(d, "b4", "b5", "b1"), {"SIGHT_LONG"}, ("F0", 32, 14, 16)),
    ("spawn_seen", lambda d: put(d, "e3", at=[24, 9.5]), {"SPAWN_SEEN"}, "s1"),
    ("cover_far", lambda d: drop(d, "c1", "c2", "c3", "c4", "c5", "c6"), {"COVER_FAR"}, "north"),
    ("landmark_hidden", lambda d: put(d, "tower", at=[41, 3], size=[3, 3, 7]), {"LANDMARK_HIDDEN"}, "n2"),
    ("dead_end", lambda d: drop(d, "r_alley"), {"DEAD_END"}, ("F0", 3, 20, 5)),
    ("route_blocked", lambda d: (new(d, "blocks", id="truck", at=[28, 25], size=[7.9, 2.5, 3]), new(d, "blocks", id="truck2", at=[46.4, 25], size=[4.6, 3, 3]),
                                 new(d, "blocks", id="fence", rect=[51.2, 25, 63.95, 25.4], height=3)), {"ROUTE_BLOCKED"}, ("F0", 28, 25, 5)),
    ("path_time", lambda d: put(d, "crit", time_s=36), {"PATH_TIME"}, "crit"),
    ("unreachable", lambda d: drop(d, "d_shed"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "shed"),
    ("clutter_even", lambda d: clutter(d, "south", 40, "even", 4, KEEP4), {"CLUTTER_EVEN"}, "south"),
]
A4 = dict(mouth={"dead_end": ((0, 12), (6.2, 12), (3, 19))})


# ------------------------------------------------------------------ 5. hub, key on a balcony, one-way drop back
def hub():
    L = Level("d5_hub", limits=dict(sight_max=33)).floor("F1", 3.2, 3).floor("F0", 0, 4)
    L.d["floors"].reverse()
    L.poly("hub", [(-6, -2.5), (-2.5, -6), (2.5, -6), (6, -2.5), (6, 2.5), (2.5, 6), (-2.5, 6), (-6, 2.5)], "hub")
    L.room("start", -2.5, -14, 2.5, -6, "start", height=3).room("east", 6, -1.5, 16, 1.5, "corridor", height=3).room("vault", 16, -5, 26, 5, "puzzle")
    L.room("exitway", 26, -1.5, 38, 1.5, "exit", height=3).room("north", -1.5, 6, 4.5, 14, "corridor", height=2.9).room("well", -6, 8, -1.5, 13, "corridor", height=2.9)
    L.room("west", -16, -1.5, -6, 1.5, "reward", height=3)
    L.door("d_s", 0, -6, 1.6).door("d_e", 6, 0, 1.4).door("d_vault", 16, 0, 1.4, state="locked", key="k1").door("d_exit", 26, 0, 1.4)
    L.door("d_n", 0.3, 6, 1.4).door("d_well", -1.5, 9.5, 1.2).door("d_w", -6, 0, 1.4)
    L.box("landmarks", "orrery", 0, 0.6, 1.8, 1.8, 3.4)
    L.box("cover", "p1", 20, 2, 1, 1, 2.2).box("cover", "p2", 22.5, -2.2, 1, 1, 2.2)
    L.spawn("s1", 0, -12.5, 90).goal("g_exit", 36, 0, "exit").goal("r_w", -14.8, 0, "reward").node("n_hub", 0, -3.4)
    L.link("st1", "stairs", ("F0", 3.5, 7.4), ("F1", 3.5, 13), 1.4)
    L.link("drop1", "drop", ("F1", -4, 13.4), ("F0", -4, 11.4), 1.2, one_way=True)
    L.f = "F1"
    L.poly("balcony", [(-6, 13), (2.5, 13), (2.5, 7), (4.5, 7), (4.5, 13), (6, 13), (6, 20), (-6, 20)], "reward").door("d_drop", -4, 13, 1.2, gap=True)
    L.goal("k1", -4, 18, "key")
    L.box("landmarks", "banner", 0, 19.6, 3, 0.2, 2.4).node("n_bal", 3.4, 14.6)
    L.path("crit", "critical", ["s1", "d_s", "n_hub", "d_n", "st1", "n_bal", "k1", "drop1", "d_well", "d_n", "d_e", "d_vault", "d_exit", "g_exit"], 27)
    L.path("west", "optional", ["n_hub", "d_w", "r_w"])
    L.beat("b1", "hub", "calm", 1, 10).beat("b2", "balcony", "reward", 4, 15).beat("b3", "vault", "puzzle", 5, 60)
    L.light("l1", 0, -2, 3.8, 200, floor="F0").light("l2", 21, 0, 3.8, 250, floor="F0").light("l3", 1, 10, 3.6, 120, floor="F0").light("l4", 0, 16, 2.8, 150)
    L.cam("C1", 0, -13, (0, 0, 1.6), floor="F0").cam("C2", 3.4, 14.4, (-4, 18, 0.8))
    return clutter(L.d, "vault", 26, "cluster", 8, [(16, 0, 1.7), (26, 0, 1.7), (20, 2, 1.1), (22.5, -2.2, 1.1)], prefix="v")


F5 = [
    ("soft_lock", lambda d: put(d, "k1", floor="F0", at=[24, 3.5]), {"KEY_LOCKED", "SOFT_LOCK", "UNREACHABLE"}, ("k1", "d_vault", "vault")),
    ("drop_trap", lambda d: drop(d, "d_well"), {"SOFT_LOCK", "ROUTE_BLOCKED"}, ("drop1", "well", "crit")),
    ("door_narrow", lambda d: put(d, "d_e", width=0.5), {"DOOR_NARROW"}, "d_e"),
    ("sight_long", lambda d: (put(d, "orrery", at=[-1, 3.2]), put(d, "d_vault", state="open", key=None)), {"SIGHT_LONG"}, ("F0", 10, 0, 1.5)),
    ("dead_end", lambda d: _untag(d, "west", "r_w"), {"DEAD_END"}, ("F0", -12, 0, 5)),
    ("landmark_hidden", lambda d: put(d, "orrery", at=[-14.4, 0.4], size=[1, 1, 2.4]), {"LANDMARK_HIDDEN"}, "n_hub"),
    ("path_time", lambda d: put(d, "crit", time_s=16.5), {"PATH_TIME"}, "crit"),
    ("route_blocked", lambda d: _crates(d, [(11, -0.95), (11, 0), (11, 0.95)], 0.93, 1.3), {"ROUTE_BLOCKED"}, ("F0", 11, 0, 2.5)),
    ("clutter_even", lambda d: clutter(d, "vault", 26, "even", 3, [(20, 2, 0.9), (22.5, -2.2, 0.9)], prefix="v"), {"CLUTTER_EVEN"}, "vault"),
    ("stairs_steep", lambda d: put(d, "st1", **{"from": ["F0", 3.5, 10.4]}), {"STAIR_STEEP", "STAIR_RISE"}, "st1"),
    ("unreachable", lambda d: drop(d, "d_w"), {"UNREACHABLE", "ROOM_NO_DOOR"}, "west"),
]
A5 = {}


# ------------------------------------------------------------------ 6. mirrored three-lane versus map
def lanes():
    L = Level("d6_lanes", limits=dict(sight_max=54, cover_gap=12), mode="mp", wall=0.4).floor("F0", 0, 4)
    L.room("map", -32, -20, 32, 20, "combat", ceiling=False)
    for s, t in ((1, "e"), (-1, "w")):
        def rect(x0, y0, x1, y1):
            return [min(s * x0, s * x1), y0, max(s * x0, s * x1), y1]
        L.add("blocks", "shield_" + t, rect=rect(22, -7, 23.5, 7), height=4).add("blocks", "north_" + t, rect=rect(4, 5, 17, 9), height=4)
        L.add("blocks", "south_" + t, rect=rect(4, -9, 17, -5), height=4).add("blocks", "top_" + t, rect=rect(7, 11.6, 9, 19.8), height=4)
        L.add("blocks", "bot_" + t, rect=rect(7, -19.8, 9, -11.6), height=4)
        L.add("blocks", "kn_" + t, rect=rect(19.2, 8.6, 20.8, 13), height=3).add("blocks", "ks_" + t, rect=rect(19.2, -13, 20.8, -8.6), height=3)
        for i, (x, y, a, b, h) in enumerate([(8, 0, 0.8, 2.4, 1.1), (15.5, 2.5, 2.4, 0.8, 1.1), (15.5, -2.5, 2.4, 0.8, 1.1), (12.5, 13, 0.8, 2.4, 1.1), (3.2, 14.5, 2.4, 0.8, 1.1),
                                             (12.5, -13, 0.8, 2.4, 1.1), (3.2, -14.5, 2.4, 0.8, 1.1), (24.5, 12.5, 2.4, 0.8, 1.1), (24.5, -12.5, 2.4, 0.8, 1.1)]):
            L.box("cover", f"c{i + 1}_{t}", s * x, y, a, b, h)
        L.spawn("a1" if s < 0 else "b1", s * 28.5, 0, 180 if s > 0 else 0, "a" if s < 0 else "b")
    L.box("blocks", "mid", 0, 0, 1.6, 3.6, 3).box("landmarks", "crane", 0, 11.4, 1.6, 1.6, 14)
    L.goal("flag_n", 0, 17, "objective").goal("flag_s", 0, -17, "objective")
    L.node("n_a", -20, 0).node("n_b", 20, 0)
    L.path("lane_n", "critical", ["a1", "flag_n", "b1"], 17).path("lane_m", "critical", ["a1", "n_a", "n_b", "b1"], 18).path("lane_s", "critical", ["a1", "flag_s", "b1"], 17)
    L.light("sun", 0, 0, 40, 3, 5600, "sun", yaw=30, pitch=-50)
    L.cam("C1", -21, 1.5, (0, 0, 1.6))
    return L.d


F6 = [
    ("spawn_seen", lambda d: drop(d, "shield_e", "shield_w", "mid"), {"SPAWN_SEEN"}, ("a1", "b1")),
    ("cover_far", lambda d: drop(d, *[f"c{i}_{t}" for i in range(1, 10) for t in "ew"], *[f"{b}_{t}" for b in ("top", "bot", "north", "south", "kn", "ks") for t in "ew"], "mid"), {"COVER_FAR"}, "map"),
    ("sight_long", lambda d: drop(d, "shield_e", "shield_w", "mid", "c1_e", "c1_w"), {"SIGHT_LONG"}, ("F0", 0, 0, 6)),
    ("route_blocked", lambda d: new(d, "blocks", id="wreck", rect=[-1.5, -19.8, 1.5, -5.2], height=3), {"ROUTE_BLOCKED"}, ("lane_s", "flag_s")),
    ("team_time", lambda d: (drop(d, "shield_e"), put(d, "b1", at=[19, 0], yaw=180)), {"TEAM_TIME", "SPAWN_SEEN"}, ("flag_n", "flag_s", "b1")),
    ("path_time", lambda d: put(d, "lane_n", time_s=28), {"PATH_TIME"}, "lane_n"),
    ("landmark_hidden", lambda d: (put(d, "crane", size=[1.6, 1.6, 3.5]),), {"LANDMARK_HIDDEN"}, ("n_a", "n_b")),
]
A6 = {}

LEVELS = {"d1_station": (station, F1, A1), "d2_arena": (arena, F2, A2), "d3_house": (house, F3, A3), "d4_yard": (yard, F4, A4), "d5_hub": (hub, F5, A5),
          "d6_lanes": (lanes, F6, A6)}
__all__ = ["LEVELS", "get"]
