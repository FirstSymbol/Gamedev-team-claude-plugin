"""A map for DarkRP: doors.Doors plus jail and job spawns that the map gives to the server by itself.
DarkRP keeps these positions in the server database, so a new map has none, and without a jail position nobody can be arrested.
  rp = DarkRP(m); rp.single(...); rp.double(...)       doors, see doors.py
  rp.jail(x, y, z)                                     where an arrested player appears (feet), one call per place in a cell
  rp.spawn("cp", x, y, z)                              spawn of a job; "cp" is the job's `command` in the server's jobs.lua
  rp.finish()                                          once, after everything
The map writes positions when the server has none, and again after a build with other positions; that replaces what an admin
set by chat commands. In between, admin changes stay. Problems are printed to the server console as [map] ..."""
import hashlib, sys
from doors import Doors

LUA = ("""function MK_AT(n) local r = {} for _, e in ipairs(ents.FindByName(n)) do r[#r+1] = e:GetPos() end return r end
function MK_Q(q) for i, f in ipairs(q) do timer.Simple(i*0.5, f) end end""",
"""function MK_RP() if not DarkRP then return end local f = [[mapkit_]]..game.GetMap()..[[.txt]] local old, sig = file.Read(f), [[@SIG]]
local new, q, J = old and old ~= sig, {}, MK_AT([[rp_jail]]) file.Write(f, sig)
if #J > 0 and (new or DarkRP.jailPosCount() == 0) then DarkRP.setJailPos(J[1]) for i = 2, #J do DarkRP.addJailPos(J[i]) end print([[[map] jail positions set: ]]..#J) end
for i, t in pairs(RPExtraTeams) do local P = MK_AT([[rp_spawn_]]..t.command) if #P > 0 and (new or #DarkRP.retrieveTeamSpawnPos(i) == 0) then
for k, v in ipairs(P) do q[#q+1] = function() if k == 1 then DarkRP.storeTeamSpawnPos(i, v) else DarkRP.addTeamSpawnPos(i, v) end end end print([[[map] spawns set: ]]..t.command..[[ ]]..#P) end end MK_Q(q) end
timer.Simple(8, MK_RP)""",
"""timer.Simple(9, function() if not DarkRP then return end local has = {} for _, t in pairs(RPExtraTeams) do has[t.command] = true end
for c in ([[@JOBS]]):gmatch([[%S+]]) do if not has[c] then print([[[map] this server has no job with command: ]]..c) end end
for g in ([[@GROUPS]]):gmatch([[[^;]+]]) do if not RPExtraTeamDoors[g] then print([[[map] this server has no door group: ]]..g) end end end)""")

class DarkRP(Doors):
    def __init__(self, m): super().__init__(m); self.jails, self.spawns, self.groups = [], {}, set()
    def jail(self, x, y, z): self.jails.append((x, y, z)); self.m.ent("info_target", (x, y, z+1), targetname="rp_jail")
    def spawn(self, job, x, y, z): self.spawns.setdefault(job, []).append((x, y, z)); self.m.ent("info_target", (x, y, z+1), targetname="rp_spawn_"+job)
    def single(self, *a, rp={}, **k): self.groups.add(rp.get("group")); super().single(*a, rp=rp, **k)
    def double(self, *a, rp={}, **k): self.groups.add(rp.get("group")); super().double(*a, rp=rp, **k)
    def finish(self):
        super().finish(); groups = sorted(self.groups - {None})
        if not self.jails: print("WARNING: no jail position: police cannot arrest anyone on this map", file=sys.stderr)
        sig = hashlib.md5(repr((self.jails, sorted(self.spawns.items()))).encode()).hexdigest()
        for c in LUA:
            c = " ".join(c.replace("@SIG", sig).replace("@JOBS", " ".join(sorted(self.spawns))).replace("@GROUPS", ";".join(groups)).split("\n"))
            if len(c) > 1020: raise ValueError(f"lua_run code is too long: {len(c)}")
            self.m.ent("lua_run", (0, 0, 0), Code=c, spawnflags=1)
