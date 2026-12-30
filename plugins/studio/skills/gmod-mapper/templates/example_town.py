"""Example of a small DarkRP town: a street, a police station with two cells, two shops, a two-storey house with a flat for sale on each storey. 16 slots."""
import random, sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from PIL import Image
from vmf import *; from plan import Level; from darkrp import DarkRP
import vtf
N = "rp_example_town"; m = Map(sky="sky_day01_01"); d = DarkRP(m)
COPS = "Cops and Mayor only"
WALL, WOOD, TILE, CEIL = "plaster/plasterwall003a", "wood/woodfloor005a", "tile/tilefloor001a", "plaster/plasterceiling003a"
CONC, PAVE, TRIM, METAL = "concrete/concretewall001a", "concrete/concretefloor005a", "concrete/concretefloor001a", "metal/metalfloor001a"
GRASS, GLASS = "nature/grassfloor002a", "glass/offwndwb"
F, X, Y, SKY = 8, 1008, 768, 640          # floor and pavement level; inner size of the world

random.seed(1)
im = Image.new("RGB", (256, 256)); im.putdata([(c, c, c+2) for c in (random.randint(52, 74) for _ in range(256*256))])
ROAD = vtf.save(N, "asphalt", im); PAINT = vtf.save(N, "paint", Image.new("RGB", (16, 16), (205, 205, 195)))

# --- 1. sealed world -------------------------------------------------------------------------------------------------
m.box((-X-16, -Y-16, -48), (X+16, Y+16, -32), NODRAW); m.box((-X-16, -Y-16, SKY), (X+16, Y+16, SKY+16), SKYBOX)
for lo, hi in (((-X-16, -Y-16), (-X, Y+16)), ((X, -Y-16), (X+16, Y+16)), ((-X, -Y-16), (X, -Y)), ((-X, Y), (X, Y+16))): m.box((*lo, -32), (*hi, SKY), SKYBOX)
def ground(x0, y0, x1, y1, z=F, mat=PAVE): m.box((x0, y0, -32), (x1, y1, z), {"top": Tex(mat, lightmap=32), "bottom": NODRAW, "*": TRIM})
ground(-X, -160, X, 160, 0, ROAD)
ground(-X, 160, X, 256); ground(-X, 640, X, Y)                               # north: pavement, back yard
for a, b in ((-X, -704), (-64, 128), (704, X)): ground(a, 256, b, 640)
ground(-X, -256, X, -160); ground(-X, -Y, X, -640)                           # south
for a, b in ((-X, -640), (-192, 64), (512, 592)): ground(a, -640, b, -256)
ground(592, -640, 944, -256, mat=GRASS); ground(944, -640, X, -256)          # square
brick = Tex("brick/brickwall003a", lightmap=32)
with m.detail():
    for lo, hi in (((-X, -Y), (-X+16, Y)), ((X-16, -Y), (X, Y)), ((-X+16, -Y), (X-16, -Y+16)), ((-X+16, Y-16), (X-16, Y))):
        m.box((*lo, 0), (*hi, 240), {"bottom": NODRAW, "*": brick}); m.box((*lo, 240), (*hi, 248), TRIM)
    for i in range(-15, 16, 2): m.box((i*64-32, -3, 0), (i*64+32, 3, .5), {"bottom": NODRAW, "*": PAINT})
    for i in range(-144, 144, 32): m.box((-24, i, 0), (40, i+16, .5), {"bottom": NODRAW, "*": PAINT})      # crossing

# --- 2. helpers ------------------------------------------------------------------------------------------------------
def lamp(x, y, z, power=90):
    m.prop("models/props/cs_office/light_ceiling.mdl", (x, y, z-6), 0, fade=1500); m.light((x, y, z-44), power=power*.7)
def sign(name, text, x, y, z, w, north, bg):
    t = Tex(vtf.sign(N, name, text, (512, 128), bg), fit=(512, 128)); y0, y1 = (y, y+4) if north else (y-4, y)
    with m.detail(): m.box((x-w/2, y0, z), (x+w/2, y1, z+w/4), {"north" if north else "south": t, "*": TRIM})
def trim(x0, y0, x1, y1, z, h=12, t=6):
    with m.detail():
        for a in (((x0-t, y0-t), (x1+t, y0)), ((x0-t, y1), (x1+t, y1+t)), ((x0-t, y0), (x0, y1)), ((x1, y0), (x1+t, y1))): m.box((*a[0], z-h), (*a[1], z+2), TRIM)

# --- 3. police -------------------------------------------------------------------------------------------------------
P = Level(m, -704, 256, -64, 640, -32, F, 192, lambda *a: CONC, WALL, roof=TRIM)
P.room("lobby", (-688, 272, -368, 432), WALL, TILE, CEIL, 144); P.room("office", (-688, 448, -368, 624), WALL, WOOD, CEIL, 144)
P.room("block", (-352, 272, -240, 624), CONC, TRIM, CEIL, 144)
P.room("cell1", (-224, 272, -80, 432), CONC, TRIM, CEIL, 144); P.room("cell2", (-224, 448, -80, 624), CONC, TRIM, CEIL, 144)
d.double(P, (-576, 256, -480, 272), "police_front", Tex(WOOD), METAL, rp=dict(own=False, title="Police"))
for r, n in (((-432, 432, -384, 448), "police_office"), ((-368, 512, -352, 560), "police_block"), ((-240, 288, -224, 336), "cell1_door"), ((-240, 464, -224, 512), "cell2_door")):
    d.single(P, r, n, rp=dict(group=COPS))
d.window(P, (-672, 256, -592, 272)); d.window(P, (-240, 352, -224, 416), bars=True); d.window(P, (-240, 528, -224, 608), bars=True)
for y in (320, 360, 400, 480, 520, 560): d.jail(-112, y, F)
for x, y in ((-560, 500), (-560, 560), (-500, 500), (-500, 560)): d.spawn("cp", x, y, F)
d.spawn("chief", -440, 590, F)
with m.detail():
    m.box((-688, 372, F), (-480, 392, F+38), WOOD); m.box((-688, 368, F+38), (-476, 396, F+42), TRIM)                    # front desk
    for a, b in ((272, 292), (604, 624)): m.box((-200, a, F+14), (-80, b, F+20), WOOD); m.box((-196, a, F), (-84, b, F+14), TRIM)
m.prop("models/props/cs_office/sofa.mdl", (-392, 328), 180, z=F, fade=1500); m.prop("models/props_combine/breendesk.mdl", (-640, 540), 0, z=F, fade=1500)
m.prop("models/props/cs_office/bookshelf1.mdl", (-520, 616), -90, z=F, fade=1500); m.prop("models/props/cs_office/bookshelf2.mdl", (-580, 616), -90, z=F, fade=1500)
for x, y in ((-530, 330), (-600, 540), (-440, 540), (-296, 350), (-296, 540), (-150, 350), (-150, 540)): lamp(x, y, F+144)
sign("police", "POLICE", -528, 256, 137, 160, False, (28, 60, 110)); trim(-704, 256, -64, 640, 192)

# --- 4. shops --------------------------------------------------------------------------------------------------------
def shop(x, n, text, bg, wall):
    L = Level(m, x, -640, x+448, -256, -32, F, 176, lambda *a: Tex(wall), WALL, roof=TRIM)
    L.room("front", (x+16, -464, x+432, -272), WALL, TILE, CEIL, 128); L.room("back", (x+16, -624, x+432, -480), WALL, TRIM, CEIL, 128)
    d.single(L, (x+368, -272, x+416, -256), f"{n}_front"); d.single(L, (x+368, -480, x+416, -464), f"{n}_back")
    d.window(L, (x+32, -272, x+320, -256), h=112, sill=32)
    with m.detail(): m.box((x+80, -412, F), (x+280, -392, F+38), WOOD); m.box((x+76, -416, F+38), (x+284, -388, F+42), TRIM)
    for i in (90, 150, 210, 270): m.prop("models/props/cs_office/bookshelf1.mdl", (x+i, -456), 90, z=F, fade=1500)
    for i in (60, 120): m.prop("models/props/cs_militia/furniture_shelf01a.mdl", (x+i, -612), 90, z=F, fade=1500)
    for a, b in ((110, -340), (320, -340), (110, -550), (320, -550)): lamp(x+a, b, F+128)
    sign(n, text, x+224, -256, 126, 176, True, bg); trim(x, -640, x+448, -256, 176); return L
S1 = shop(-640, "shop1", "GROCERY", (30, 105, 50), "brick/brickwall001a"); S2 = shop(64, "shop2", "HARDWARE", (130, 60, 25), "brick/brickwall014a")

# --- 5. house: one flat for sale on each storey, common stair hall ---------------------------------------------------
HB = lambda *a: Tex("brick/brickwall009a")
H1 = Level(m, 128, 256, 704, 640, -32, F, 144, HB, WALL); H2 = Level(m, 128, 256, 704, 640, 144, 152, 304, HB, WALL, roof=TRIM)
H1.room("stairs", (144, 272, 240, 560), WALL, TILE, CEIL, 128, top=True); H1.room("hall", [(240, 272, 336, 624), (144, 560, 240, 624)], WALL, TILE, CEIL, 128)
H2.room("stairs", (144, 272, 240, 560), WALL, TILE, CEIL, 128, void=True); H2.room("hall", [(240, 272, 336, 624), (144, 560, 240, 624)], WALL, TILE, CEIL, 128)
d.double(H1, (240, 256, 336, 272), "house_front", Tex(WOOD), METAL, rp=dict(own=False, title="House 4"))
for L, n in ((H1, "flat1"), (H2, "flat2")):
    L.room("living", (352, 272, 688, 448), WALL, WOOD, CEIL, 128); L.room("bedroom", (352, 464, 688, 624), WALL, WOOD, CEIL, 128)
    d.single(L, (336, 368, 352, 416), n); L.door(592, 448, 656, 464, 108)                      # one door = one purchase; the bedroom has a bare opening
    d.window(L, (400, 256, 480, 272)); d.window(L, (560, 256, 640, 272)); d.window(L, (688, 512, 704, 592))
    z = L.zf
    m.prop("models/props/cs_office/sofa.mdl", (520, 422), -90, z=z, fade=1200); m.prop("models/props/cs_militia/table_kitchen.mdl", (520, 340), 90, z=z, fade=1200)
    m.prop("models/props/de_inferno/bed.mdl", (404, 592), 0, z=z, fade=1200); m.prop("models/props_c17/furniturestove001a.mdl", (668, 306), 180, z=z, fade=1200)
    m.prop("models/props/cs_office/bookshelf2.mdl", (500, 616), -90, z=z, fade=1200)
    for x, y in ((420, 350), (610, 350), (440, 540), (610, 540), (288, 380), (288, 560)): lamp(x, y, z+128, 80)
d.window(H2, (160, 256, 224, 272))
with m.detail():
    m.stairs((144, 344, F), "+y", 18, 96, TRIM)
    m.box((240, 272, 136), (244, 560, 188), WALL); m.box((238, 272, 188), (246, 560, 192), WOOD)          # parapet; hides the slab edge
    m.box((144, 272, 136), (240, 272.5, 152), WALL)
sign("house", "HOUSE 4", 288, 256, 142, 96, False, (70, 70, 75)); trim(128, 256, 704, 640, 304)

# --- 6. street, square, light, spawns --------------------------------------------------------------------------------
for x in (-832, -256, 100, 832):
    for y, a in ((184, 0), (-184, 0)): m.prop("models/props/de_inferno/light_streetlight.mdl", (x, y), a, z=F, fade=3000)
for x, y in ((640, -590), (890, -590), (640, -310), (890, -310)): m.prop("models/props/de_inferno/tree_small.mdl", (x, y), x, z=F, fade=3500)
for y in (-520, -400): m.prop("models/props/de_inferno/bench_wood.mdl", (975, y), 180, z=F, fade=2000)
m.prop("models/props_junk/trashdumpster02.mdl", (-64, -560), 0, z=F, fade=2500); m.prop("models/props_trainstation/trashcan_indoor001a.mdl", (560, -230), 0, z=F, fade=1500)
SP = [(x, y) for y in (-540, -480, -420, -360) for x in (676, 736, 796, 856)]
for x, y in SP: m.ent("info_player_start", (x, y, F+2), angles="0 90 0")
m.sun(pitch=-50, yaw=60, ambient="165 185 215 130")
for q in ((0, 0, 72), (-528, 320, 72), (-528, 540, 72), (-296, 440, 72), (-416, -340, 72), (288, -340, 72), (520, 380, 72), (520, 380, 216), (768, -450, 72)): m.ent("env_cubemap", q)

for L, s in ((P, "lobby"), (S1, "front"), (S2, "front"), (H1, "hall"), (H2, "hall")): L.build()
d.finish()
for L, s in ((P, "lobby"), (S1, "front"), (S2, "front"), (H1, "hall"), (H2, "hall")):
    if bad := L.reach(s): sys.exit(f"unreachable rooms: {bad}")
d.write_data(N); print(m.save(N))
