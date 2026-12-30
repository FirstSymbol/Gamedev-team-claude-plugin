"""python tools/shot.py <map> [--test] ["x y z pitch yaw" ...]   tests/<map>.lua and screenshots in shots/ (old shots of the map are replaced)
  fire:<name or class>:<input>   fire before shooting, e.g. fire:func_button:Press
  --gamemode=darkrp      run in another gamemode (it must be installed in the game)
python tools/shot.py <map> --cubemaps    build reflections (writes into the bsp in the game, copy in out/)
python tools/shot.py <map> --nav         build bot navigation (.nav)
Run in the background: the game loads for about a minute. It runs on a hidden desktop (bg.py) and closes itself."""
import json, shutil, sys, time
import bg
from config import BIN, GAME, GMOD, ROOT

LUA = r'''
if SERVER then
  AddCSLuaFile() util.AddNetworkString("cl_mapshot") util.AddNetworkString("cl_mapcam")
  local shots, fires = util.JSONToTable([==[@SHOTS]==]), util.JSONToTable([==[@FIRES]==])
  local results, DIR = {}, "cl_mapshot/"
  file.CreateDir("cl_mapshot")
  local function T(name, ok, info) results[#results+1] = {name, ok and true or false, tostring(info or "")} end
  local function flush() file.Write(DIR .. "results.txt", util.TableToJSON(results)) end
  local TEST = (function()
@TEST
  end)()
  local function shoot(p)
    for _, f in ipairs(fires) do
      local es = ents.FindByName(f[1]) if #es == 0 then es = ents.FindByClass(f[1]) end
      for _, e in ipairs(es) do e:Fire(f[2]) end
    end
    if #shots == 0 then file.Write(DIR .. "done.txt", "ok") return end
    p:SetMoveType(MOVETYPE_NOCLIP) p:StripWeapons()
    for i, s in ipairs(shots) do timer.Simple(i * 2.2, function()
      p:SetPos(Vector(s[1], s[2], s[3]) - Vector(0, 0, 64)) p:SetEyeAngles(Angle(s[4], s[5], 0))
      timer.Simple(1.7, function() net.Start("cl_mapshot") net.WriteUInt(i, 8) net.WriteBool(i == #shots) net.Send(p) end)
      net.Start("cl_mapcam") net.WriteVector(Vector(s[1], s[2], s[3])) net.WriteAngle(Angle(s[4], s[5], 0)) net.Send(p)
    end) end
  end
  hook.Add("PlayerInitialSpawn", "cl_mapshot", function(p) timer.Simple(4, function()
    if not IsValid(p) then return end
    if @NAV then navmesh.BeginGeneration() return end
    if not TEST then return shoot(p) end
    local co = coroutine.create(function()
      local ok, err = pcall(TEST, T, p, function(s) timer.Simple(s, function() CL_RESUME() end) coroutine.yield() end)
      if not ok then T("TEST ERROR", false, err) end
      flush() shoot(p)
    end)
    function CL_RESUME() local ok, e = coroutine.resume(co) if not ok then T("ERROR", false, e) flush() file.Write(DIR .. "done.txt", "ok") end end
    CL_RESUME()
  end) end)
else
  hook.Add("Initialize", "cl_mapshot", function() notification.AddLegacy = function() end end)
  hook.Add("HUDShouldDraw", "cl_mapshot", function() return false end)
  net.Receive("cl_mapcam", function()  -- fixed camera: on the hidden desktop the mouse drifts the view
    local v = {origin = net.ReadVector(), angles = net.ReadAngle(), fov = 90, drawviewer = false}
    hook.Add("CalcView", "cl_mapshot", function() return v end)
    timer.Simple(0.2, function() CL_F, CL_T = {}, SysTime() hook.Add("PreRender", "cl_fps", function() local n = SysTime() CL_F[#CL_F+1] = n - CL_T CL_T = n end) end)
  end)
  net.Receive("cl_mapshot", function()
    local i, last = net.ReadUInt(8), net.ReadBool()
    hook.Add("PostRender", "cl_mapshot", function()
      hook.Remove("PostRender", "cl_mapshot") file.CreateDir("cl_mapshot")
      file.Write("cl_mapshot/fps" .. i .. ".txt", (function() table.sort(CL_F) return math.Round(1 / math.max(1e-4, CL_F[math.ceil(#CL_F / 2)] or 1)) end)())
      local d = render.Capture({format="jpg", quality=90, x=0, y=0, w=ScrW(), h=ScrH()})
      file.CreateDir("cl_mapshot") file.Write("cl_mapshot/" .. i .. ".jpg", d or "")
      if last then file.Write("cl_mapshot/done.txt", "ok") end
    end)
  end)
end
'''

def main():
    name, rest = sys.argv[1], sys.argv[2:]
    cube, nav = "--cubemaps" in rest, "--nav" in rest
    fires = [a[5:].split(":") for a in rest if a.startswith("fire:")]
    shots = [[float(v) for v in a.split()] for a in rest if not a.startswith(("fire:", "--"))]
    test = ""
    if "--test" in rest:
        data = ROOT / "out" / f"{name}.data.lua"
        test = (data.read_text(encoding="utf-8") if data.exists() else "") + (ROOT / "tests" / f"{name}.lua").read_text(encoding="utf-8")
    addon, data = GAME / "addons" / "cl_mapshot", GAME / "data" / "cl_mapshot"
    shutil.rmtree(data, ignore_errors=True)
    if shots:
        (ROOT / "shots").mkdir(exist_ok=True)
        for f in (ROOT / "shots").glob(f"{name}_*.jpg"): f.unlink()
    if not cube:
        f = addon / "lua" / "autorun" / "cl_mapshot.lua"; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(LUA.replace("@SHOTS", json.dumps(shots)).replace("@FIRES", json.dumps(fires))
                     .replace("@NAV", str(nav).lower()).replace("@TEST", test), encoding="utf-8")
    bsp, navf = GAME / "maps" / f"{name}.bsp", GAME / "maps" / f"{name}.nav"
    watch = bsp if cube else navf
    before = watch.stat().st_mtime if watch.exists() else 0
    log = GAME / "console.log"; pos = log.stat().st_size if log.exists() else 0
    p = bg.Proc([BIN / "gmod.exe", "-game", "garrysmod", "-windowed", "-noborder", "-w", "1280", "-h", "720",
                          "-novid", "-nosound", "-condebug", "-noworkshop", "-nochromium", "-multirun",
                          *(["-buildcubemaps"] if cube else []), "+sv_cheats", "1", "+sv_lan", "1", "+fps_max", "0", "+mat_vsync", "0", "+maxplayers", "1",
                          "+gamemode", next((a[11:] for a in rest if a.startswith("--gamemode=")), "sandbox"), "+map", name], GMOD, {"SteamAppId": "4000", "SteamGameId": "4000"})
    bad, ok = 0, False
    try:
        end = time.time() + 240  # on a busy PC the map loads for more than a minute
        def ready():
            if cube or nav: return watch.exists() and watch.stat().st_mtime > before and time.time() - watch.stat().st_mtime > 4
            return (data / "done.txt").exists()
        while time.time() < end and p.poll() is None and not ready(): time.sleep(0.5)
        time.sleep(0.5); ok = ready() or (cube and p.poll() is not None and bsp.stat().st_mtime > before)
        if (data / "results.txt").exists():
            for n, good, info in json.loads((data / "results.txt").read_text(encoding="utf-8")):
                bad += not good; print("  OK " if good else " FAIL", n, "|", info)
        for j in sorted(data.glob("*.jpg"), key=lambda f: int(f.stem)):
            print(shutil.copy(j, ROOT / "shots" / f"{name}_{j.name}"), "FPS:", (data / f"fps{j.stem}.txt").read_text())
        if cube and ok: shutil.copy(bsp, ROOT / "out" / bsp.name)
        print(f"ok, failed tests: {bad}" if ok else f"NOT FINISHED, game code {p.poll()}, see garrysmod/console.log")
        if log.exists():
            with open(log, encoding="utf-8", errors="ignore") as fh:
                fh.seek(pos if log.stat().st_size >= pos else 0)
                for l in dict.fromkeys(l.strip() for l in fh):
                    if any(k in l.lower() for k in ("[map]", "lua error", "cl_mapshot", name, "bad ", "no such", "error")) and "Map:" not in l: print("  console:", l[:200])
    finally:
        if not ok:
            for h in p.windows(): print("  game window:", bg.text(h), [bg.text(c) for c in bg.children(h)][:4])
        p.kill()
        time.sleep(1)
        shutil.rmtree(addon, ignore_errors=True); shutil.rmtree(data, ignore_errors=True)
    sys.exit(0 if ok and not bad else 1)

if __name__ == "__main__": main()
