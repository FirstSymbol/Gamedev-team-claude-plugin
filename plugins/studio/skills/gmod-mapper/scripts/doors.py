"""Hinged doors with areaportals and DarkRP settings. L = a plan.Level storey.
rp = DarkRP settings, read by the gamemode from the map (harmless in sandbox):
  rp=dict()                             players can buy the door (default)
  rp=dict(own=False, title="City Hall") not for sale, text on the door
  rp=dict(group="Cops and Mayor only")  keys only for this door group (exact name from the server's doorgroups.lua / jobrelated.lua)
  A door with a group starts LOCKED (cells, offices); locked=False / locked=True overrides it for any door.
  rp=dict(lockpick=False)               lockpick does not work"""
# vbsp strips non-Latin text from keyvalues, so lua_run sets the titles: call Doors.finish() once at the end.
def rp_keys(own=True, title=None, group=None, lockpick=True, locked=None):
    k = {}
    if not own: k["DarkRPNonOwnable"] = 1
    if group: k["DarkRPDoorGroup"] = group
    if not lockpick: k["DarkRPCanLockpick"] = 0
    return k

class Doors:
    def __init__(self, m): self.m, self.n, self.list, self.titles, self.seconds, self.locked, self.sale = m, 0, [], {}, 0, [], []
    def finish(self):
        """Door titles, and no battering ram on the second leaf (it would bypass the warrant check)."""
        run = lambda code: self.m.ent("lua_run", (0, 0, 0), Code=code, spawnflags=1)
        if self.seconds: run("if DarkRP then hook.Add([[canDoorRam]], [[map_doors]], function(p, t, e) if IsValid(e) and e:CreatedByMap() and e:GetName():EndsWith([[_b]]) then return false end end) end")
        for nm, t in self.titles.items():
            b = ",".join(map(str, t.encode("utf-8")))
            code = f"timer.Simple(5, function() if DarkRP then for _, e in ipairs(ents.FindByName([[{nm}]])) do if not e:getKeysTitle() then e:setKeysTitle(string.char({b})) end end end end)"
            if len(code) > 1000: raise ValueError(f"door title too long: {t}")
            run(code)
    def portal(self, lo, hi, door):
        self.n += 1
        self.m.ent("func_areaportal", None, [(lo, hi, "tools/toolsareaportal")], portalnumber=self.n, StartOpen=0, target=door, PortalVersion=1)
    def _note(self, name, rp):
        lock = rp.get("locked"); lock = bool(rp.get("group")) if lock is None else lock
        if lock: self.locked.append(name)
        if rp.get("own", True) and not rp.get("group"): self.sale.append(name)
        return 2048 if lock else 0
    def window(self, L, r, h=104, sill=32, bars=False, glass="glass/offwndwb", frame="metal/metalfloor001a"):
        """Opening with glass or bars. Its areaportal is always open: the door portals of the room still separate two areas."""
        x0, y0, x1, y1 = r; L.door(*r, h, sill); ns = x1-x0 > y1-y0; c = (y0+y1)/2 if ns else (x0+x1)/2; a0, a1 = (x0, x1) if ns else (y0, y1)
        z0, z1 = L.zf+sill, L.zf+h; q = lambda a, b, t, u, z, w: ((a, c+t, z), (b, c+u, w)) if ns else ((c+t, a, z), (c+u, b, w)); self.n += 1
        self.m.ent("func_areaportal", None, [(*q(a0, a1, -1, 1, z0, z1), "tools/toolsareaportal")], portalnumber=self.n, StartOpen=1, PortalVersion=1)
        with self.m.detail():
            if bars:
                for a in range(int(a0)+6, int(a1), 12): self.m.box(*q(a-1, a+1, 2, 4, z0, z1), frame)
            else:
                self.m.box(*q(a0+3, a1-3, 2, 3, z0+3, z1-3), glass)
                for a, b, u, v in ((a0, a1, z0, z0+3), (a0, a1, z1-3, z1), (a0, a0+3, z0+3, z1-3), (a1-3, a1, z0+3, z1-3)): self.m.box(*q(a, b, 0, 5, u, v), frame)
    def write_data(self, name):
        """Facts for tests/<map>.lua: DOORS, LOCKED, SALE."""
        from config import ROOT
        q = lambda v: "{" + ",".join(f'"{x}"' for x in v) + "}"; (ROOT / "out").mkdir(exist_ok=True)
        (ROOT / "out" / f"{name}.data.lua").write_text("DOORS = {" + ",".join(f'{{"{a}",{b},{c},{z},"{o}",{w}}}' for a, b, c, z, o, w in self.list)
            + f"}}\nLOCKED = {q(self.locked)}\nSALE = {q(self.sale)}\n", encoding="utf-8")
    def _open(self, L, r, w, h):
        x0, y0, x1, y1 = r; L.door(*r, h); ns = x1-x0 == w; cx, cy, z = (x0+x1)/2, (y0+y1)/2, L.zf
        if not ns and y1-y0 != w: raise ValueError(f"opening {r}: width must be {w}")
        return ns, cx, cy, z, ((x0, cy-1, z) if ns else (cx-1, y0, z), (x1, cy+1, z+h) if ns else (cx+1, y1, z+h))
    def single(self, L, r, name, skin=2, rp={}, h=108):
        """Model door 48x108."""
        if rp.get("title"): self.titles[name] = rp["title"]
        ns, cx, cy, z, p = self._open(L, r, 48, h); at, yaw = ((r[2], cy, z+54), 90) if ns else ((cx, r[1], z+54), 0)
        self.m.ent("prop_door_rotating", at, targetname=name, model="models/props_c17/door01_left.mdl", skin=skin, hardware=1, angles=f"0 {yaw} 0", spawnflags=8192+self._note(name, rp),
                   distance=90, speed=140, returndelay=-1, axis=", ".join([f"{at[0]} {at[1]} {at[2]}"]*2), solid=6, **rp_keys(**rp))
        self.portal(*p, name); self.list.append((name, cx, cy, z, "y" if ns else "x", 48))
    def double(self, L, r, name, face, edge, rp={}, h=128, wait=5, metal=False):
        """Double door, 96 wide. The main leaf `name` is sold and locked; the second, name_b, always stays locked
        and obeys only the main one, so the lock cannot be bypassed through it."""
        self.seconds += 1; flag = self._note(name, rp)
        if rp.get("title"): self.titles[name] = self.titles[name+"_b"] = rp["title"]
        ns, cx, cy, z, p = self._open(L, r, 96, h); x0, y0 = r[:2]
        snd = ("doors/door_metal_medium_open1.wav", "doors/door_metal_medium_close1.wav") if metal else ("doors/wood_move1.wav", "doors/wood_stop1.wav")
        for k, nm in ((0, name), (1, name+"_b")):
            a, b = (0, 47.5) if k == 0 else (48.5, 96); q = 41 if k == 0 else 53
            lo, hi = ((x0+a, cy-3, z+1), (x0+b, cy+3, z+h-1)) if ns else ((cx-3, y0+a, z+1), (cx+3, y0+b, z+h-1))
            solids = [(lo, hi, {**{f: face for f in (("south", "north") if ns else ("west", "east"))}, "*": edge})]
            for s in (-1, 1):
                u, v = sorted((s*3, s*5)); solids.append(((x0+q, cy+u, z+40), (x0+q+2, cy+v, z+60), edge) if ns else ((cx+u, y0+q, z+40), (cx+v, y0+q+2, z+60), edge))
            out = [("OnOpen", name+"_b", "Unlock", "", 0), ("OnOpen", name+"_b", "Open", "", .02), ("OnClose", name+"_b", "Close", "", 0)] if k == 0 else [("OnLockedUse", name, "Use", "", 0), ("OnFullyClosed", nm, "Lock", "", 0)]
            keys = rp_keys(**rp) if k == 0 else rp_keys(own=False, lockpick=False)
            self.m.ent("func_door_rotating", (x0+96*k, cy, z+h/2) if ns else (cx, y0+96*k, z+h/2), solids, out, targetname=nm, spawnflags=256+(2048 if k else flag),
                       distance=90, speed=110, wait=wait, noise1=snd[0], noise2=snd[1], dmg=0, angles="0 0 0", **keys)
        self.portal(*p, name); self.list.append((name, cx, cy, z, "y" if ns else "x", 96))
