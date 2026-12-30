-- Works for every DarkRP map of the kit: DOORS, LOCKED, SALE come from write_data(). Add checks of your own map (stairs, lifts) at MAP CHECKS.
-- T(name, ok, info) records a check; p = the player; wait(seconds) lets the game run.
return function(T, p, wait)
  local function one(n) return ents.FindByName(n)[1] end
  local function near(n) local b = 1e9 for _, e in ipairs(ents.FindByName(n)) do b = math.min(b, e:GetPos():Distance(p:GetPos())) end return math.Round(b, 1) end
  local function turn(e, a) return math.abs(math.AngleDifference(e:GetAngles().y, a)) end
  local locked = {} for _, n in ipairs(LOCKED) do locked[n] = true end
  for _, n in ipairs(LOCKED) do T(n .. ": locked at map start", one(n):GetInternalVariable("m_bLocked") == true, one(n):GetInternalVariable("m_bLocked")) end
  p:SetMoveType(MOVETYPE_NOCLIP) p:SetPos(Vector(0, 0, 500))
  for _, d in ipairs(DOORS) do
    local e = one(d[1])
    if not e then T(d[1] .. ": exists", false) else
      local a0 = e:GetAngles().y
      e:Fire("Unlock") e:Fire("Open", "", 0.05) wait(1.7)
      T(d[1] .. ": opens about 90", turn(e, a0) > 80 and turn(e, a0) < 100, turn(e, a0))
      local o = d[5] == "y" and Vector(0, 40, 0) or Vector(40, 0, 0) local c = Vector(d[2], d[3], d[4] + 1)
      local tr = util.TraceHull({start = c - o, endpos = c + o, mins = Vector(-16, -16, 0), maxs = Vector(16, 16, 71), filter = {p, e, one(d[1] .. "_b")}, mask = MASK_PLAYERSOLID})
      T(d[1] .. ": a player fits through", not tr.Hit, tr.Entity)
      e:Fire("Close") wait(1.7) T(d[1] .. ": closes", turn(e, a0) < 2, turn(e, a0))
      if locked[d[1]] then e:Fire("Lock") end
    end
  end
  local S = ents.FindByClass("info_player_start") T("16 or more spawns", #S >= 16, #S)
  for i, s in ipairs(S) do local q = s:GetPos()
    T("spawn " .. i .. " is free", not util.TraceHull({start = q, endpos = q, mins = Vector(-16, -16, 0), maxs = Vector(16, 16, 72), filter = p, mask = MASK_PLAYERSOLID}).StartSolid, q)
  end
  -- MAP CHECKS. Stairs of example_town.py:
  if game.GetMap() == "rp_example_town" then
    p:SetPos(Vector(192, 320, 9)) p:SetMoveType(MOVETYPE_WALK) wait(0.3)
    for i = 1, 60 do p:SetLocalVelocity(Vector(0, 190, 0)) wait(0.05) end
    T("stairs: a player walks to the upper storey", p:GetPos().z > 150 and p:GetPos().y > 560, p:GetPos())
  end
  T("DarkRP runs", DarkRP ~= nil, engine.ActiveGamemode()) if not DarkRP then return end
  p:changeTeam(TEAM_CITIZEN, true) wait(1)
  local function buy(d, want)
    local e, v = one(d[1]), d[5] == "y" and Vector(0, 60, 0) or Vector(60, 0, 0)
    p:setDarkRPVar("money", 1000) p:SetMoveType(MOVETYPE_NOCLIP)
    p:SetPos(Vector(d[2], d[3], d[4]) - v) wait(0.3) p:SetEyeAngles((e:WorldSpaceCenter() - p:EyePos()):Angle())
    local seen = p:GetEyeTrace().Entity p:Say("/toggleown") wait(0.6)
    local own, cash = e:isKeysOwnedBy(p) or false, p:getDarkRPVar("money")
    T("DarkRP: " .. d[1] .. (want and " can be bought" or " cannot be bought"), seen == e and own == want and (cash < 1000) == want, tostring(seen) .. " owned " .. tostring(own) .. " money " .. cash)
    if own then e:keysUnOwn(p) end wait(1)
  end
  local sale = {} for _, n in ipairs(SALE) do sale[n] = true end
  for _, d in ipairs(DOORS) do buy(d, sale[d[1]] or false) end
  for _, n in ipairs(LOCKED) do T("DarkRP: " .. n .. " has no keys for a citizen", not p:canKeysUnlock(one(n)), one(n):getKeysDoorGroup()) end
  T("DarkRP: the map gave the server its jail positions", DarkRP.jailPosCount() > 0 and DarkRP.jailPosCount() == #ents.FindByName("rp_jail"), DarkRP.jailPosCount())
  for i, j in ipairs(ents.FindByName("rp_jail")) do local q = j:GetPos()
    T("jail place " .. i .. " is free", not util.TraceHull({start = q, endpos = q, mins = Vector(-16, -16, 0), maxs = Vector(16, 16, 72), filter = p, mask = MASK_PLAYERSOLID}).StartSolid, q) end
  p:SetMoveType(MOVETYPE_WALK) p:arrest(60, p) wait(1.5) T("DarkRP: an arrested player is in a cell", p:isArrested() and near("rp_jail") < 40, near("rp_jail"))
  local cell, best = nil, 1e9  -- the locked door nearest to the jail position the prisoner stands on
  for _, n in ipairs(LOCKED) do local r = one(n):WorldSpaceCenter():Distance(p:GetPos()) if r < best then cell, best = one(n), r end end
  if not cell then T("DarkRP: the cell has a locked door", false) else
    local a = cell:GetAngles().y cell:Use(p, p, USE_ON, 1) wait(1.2) T("DarkRP: the prisoner cannot open " .. cell:GetName(), turn(cell, a) < 2, turn(cell, a))
    cell:Fire("Unlock") wait(0.2) cell:Use(p, p, USE_ON, 1) wait(1.6) T("control: the same prisoner opens it when unlocked", turn(cell, a) > 80, turn(cell, a)) cell:Fire("Close") wait(1.7) cell:Fire("Lock") wait(0.2)
  end
  p:unArrest(p) wait(2) T("DarkRP: a released player is outside the cells", not p:isArrested() and near("rp_jail") > 200, near("rp_jail"))
  for i, job in pairs(RPExtraTeams) do local want = #ents.FindByName("rp_spawn_" .. job.command)
    if want > 0 then
      T("DarkRP: spawns stored for " .. job.command, #DarkRP.retrieveTeamSpawnPos(i) == want, #DarkRP.retrieveTeamSpawnPos(i))
      p:changeTeam(i, true) p:Spawn() wait(1) T("DarkRP: " .. job.command .. " spawns at its place", near("rp_spawn_" .. job.command) < 40, near("rp_spawn_" .. job.command))
    end
  end
  p:changeTeam(TEAM_POLICE, true) wait(1)
  for _, n in ipairs(LOCKED) do if one(n):getKeysDoorGroup() == "Cops and Mayor only" then T("DarkRP: police have keys to " .. n, p:canKeysUnlock(one(n)) == true, "") end end
end
