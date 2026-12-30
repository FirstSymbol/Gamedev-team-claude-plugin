"""Example for DarkRP: a shop and a police room with a cell. Plan, doors with areaportals, jail, job spawns, sign, sky, light."""
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from vmf import *; from plan import Level; from darkrp import DarkRP;
import vtf
N = "rp_example"; m = Map(sky="sky_day01_01"); d = DarkRP(m)
WALL, FLOOR, CEIL, OUT = "plaster/plasterwall003a", "wood/woodfloor005a", "plaster/plasterceiling003a", "concrete/concretewall001a"

# 1. Sealed outer box: ground, four sky walls, sky ceiling. The ground stops under the house (its floor is the plan).
S = 1024
for lo, hi in (((-S, -S), (S, -256)), ((-S, 256), (S, S)), ((-S, -256), (-384, 256)), ((384, -256), (S, 256))):
    m.box((*lo, -32), (*hi, 0), {"top": "concrete/concretefloor005a", "*": NODRAW})
m.box((-S-16, -S-16, -48), (S+16, S+16, -32), NODRAW); m.box((-S-16, -S-16, 512), (S+16, S+16, 528), SKYBOX)
for lo, hi in (((-S-16, -S-16), (-S, S+16)), ((S, -S-16), (S+16, S+16)), ((-S, -S-16), (S, -S)), ((-S, S), (S, S+16))): m.box((*lo, -32), (*hi, 512), SKYBOX)

# 2. House: rooms on the 16-unit grid; walls appear by themselves between them.
L = Level(m, -384, -256, 384, 256, -32, 0, 160, lambda *a: OUT, WALL, roof="concrete/concretefloor001a")
L.room("hall", (-368, -240, 368, 48), WALL, FLOOR, CEIL, 144)
L.room("shop", (-368, 64, -16, 240), WALL, FLOOR, CEIL, 128); L.room("cops", (0, 64, 224, 240), WALL, FLOOR, CEIL, 128)
L.room("cell", (240, 64, 368, 240), WALL, "concrete/concretefloor001a", CEIL, 128)
d.double(L, (-48, -256, 48, -240), "front", Tex("wood/woodfloor005a"), "metal/metalfloor001a", rp=dict(own=False, title="Entrance"))
d.single(L, (-224, 48, -176, 64), "d_shop")
d.single(L, (96, 48, 144, 64), "d_cops", rp=dict(group="Cops and Mayor only"))
d.single(L, (224, 128, 240, 176), "d_cell", rp=dict(group="Cops and Mayor only"))
for x, y in ((288, 100), (336, 100), (336, 210)): d.jail(x, y, 0)      # inside the locked cell
for x, y in ((40, 100), (40, 160)): d.spawn("cp", x, y, 0); d.spawn("chief", x, y+50, 0)
L.build(); d.finish()
if bad := L.reach("hall"): sys.exit(f"unreachable rooms: {bad}")

# 3. Details, light, spawns
m.ent("func_detail", solids=[((-64, -258, 132), (64, -256, 156), {"south": Tex(vtf.sign(N, "sign", "OFFICE", (512, 128)), fit=(512, 128)), "*": NODRAW})])
for x, y in ((-240, -100), (0, -100), (240, -100), (-190, 150), (110, 150), (304, 150)): m.light((x, y, 112), power=110)
m.sun()
for i in range(16): m.ent("info_player_start", (-224+i%8*64, -640-i//8*64, 2), angles="0 90 0")
for x, y in ((-300, 200), (300, 200), (0, -500)): m.ent("env_cubemap", (x, y, 64))
d.write_data(N); print(m.save(N))
