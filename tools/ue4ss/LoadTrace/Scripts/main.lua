-- SPDX-FileCopyrightText: 2026 hiro98 (vale981) and the ACR Remixer contributors
-- SPDX-License-Identifier: GPL-3.0-or-later

-- LoadTrace (acr-stagegen): finds what a crash during stage loading was
-- loading. Appends one line per new level (= world partition cell), static
-- mesh and PCG component of a generated stage to ../loadtrace.txt, flushed
-- at once, so the last lines before a crash name the culprit.
local here = debug.getinfo(1, "S").source:sub(2):gsub("\\", "/"):match("(.*/)")
local OUT = here .. "../loadtrace.txt"
local f = io.open(OUT, "w")
local t0 = os.clock()
local n = 0

local function log(kind, obj)
    local ok, name = pcall(function() return obj:GetFullName() end)
    if not ok then name = "?" end
    -- generated stages only (own level, its copied assets, the other level's cells)
    if kind ~= "level" and not (string.find(name, "Stagegen", 1, true) or string.find(name, "/SG", 1, true)) then
        return
    end
    n = n + 1
    f:write(string.format("%8.2f %6d %-6s %s\n", os.clock() - t0, n, kind, name))
    f:flush()
end

-- fast load tests: ../open.txt names a level; once the main menu is up, the
-- mod opens that level directly (no menus, service park or car), once per
-- game process (ACR restarts itself once at launch; the test deletes the
-- file). Nothing touches the game in the first 20 s (scheduling game-thread
-- callbacks during the logo intro crashed UE4SS natively).
local OPEN = here .. "../open.txt"
local T0, menu, opened = os.time(), false, false
local function open_pending() -- level path, seconds to wait after start (2nd word, default 20)
    local g = io.open(OPEN, "r")
    if not g then return nil end
    local line = g:read("*l") or ""; g:close()
    local lvl, wait = line:match("^%s*(%S+)%s*(%d*)")
    return lvl, tonumber(wait) or 20
end
LoopAsync(1000, function()
    if not menu then return false end
    local lvl, wait = open_pending()
    if lvl and os.time() - T0 < wait then return false end
    if not lvl or opened then return true end -- nothing (more) to do: stop polling
    ExecuteInGameThread(function()
        if opened then return end
        for _, pc in ipairs(FindAllOf("PlayerController") or {}) do
            if pc:IsValid() then
                opened = true
                f:write("open " .. lvl .. "\n"); f:flush()
                StaticFindObject("/Script/Engine.Default__KismetSystemLibrary"):ExecuteConsoleCommand(pc, "open " .. lvl, pc)
                return
            end
        end
    end)
    return false
end)

NotifyOnNewObject("/Script/Engine.Level", function(o)
    log("level", o)
    if not menu and string.find(o:GetFullName(), "MainMenu", 1, true) then menu = true end
end)
NotifyOnNewObject("/Script/Engine.StaticMesh", function(o) log("mesh", o) end)
NotifyOnNewObject("/Script/PCG.PCGComponent", function(o) log("pcg", o) end)
NotifyOnNewObject("/Script/Engine.StaticMeshComponent", function(o) log("smc", o) end)
f:write("LoadTrace ready\n")
f:flush()
