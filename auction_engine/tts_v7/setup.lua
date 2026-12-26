-- Venture Capital v7: setup helper.
-- Built by auction_engine/tts_v7/build.py; the CONFIG block below is filled in by the build.
-- The table layout is the one saved in the layout template (Josh's arrangement); this script only deals the
-- game out. Players do the rest by hand, like the physical game.

--CONFIG--

local SEATS = {"Orange", "Teal", "Purple", "Blue"}          -- clockwise from the start player
local done = false

local function obj(guid) return getObjectFromGUID(guid) end

local function vec(t) return Vector(t[1], t[2], t[3]) end

-- A point on the board, from its position in the board's own frame (the frame its snap points use).
local function onBoard(localPos, lift)
    local board = obj(BOARD)
    local p = board.positionToWorld(vec(localPos))
    p.y = p.y + (lift or 0.5)
    return p
end

-- Seats by player count (Dec 3): Orange and Blue sit on the side the board and cards read upright from, so a
-- 2-player game uses them, and a 3-player game adds Teal across the table. Listed clockwise from the start player.
local GAME_SEATS = {
    [2] = {"Orange", "Blue"},
    [3] = {"Orange", "Teal", "Blue"},
    [4] = {"Orange", "Teal", "Purple", "Blue"},
}

-- Players sitting anywhere else (another game colour, or White, Red, ... ) move to the free game seats in order.
local function moveSeated(seats)
    local wanted, free = {}, {}
    for _, c in ipairs(seats) do wanted[c] = true end
    for _, c in ipairs(seats) do
        if not Player[c].seated then table.insert(free, c) end
    end
    for _, c in ipairs(getSeatedPlayers()) do
        if not wanted[c] and c ~= "Grey" and c ~= "Black" and #free > 0 then
            local to = table.remove(free, 1)
            local name = Player[c].steam_name or c
            Player[c].changeColor(to)
            broadcastToAll(name .. " moved from " .. c .. " to " .. to .. ".", {0.9, 0.9, 0.8})
        end
    end
end

-- Extra starting resources by player count and seat: 3 players start with $6 / $7 / $8 in seat order (Dec 5, v6
-- final); with 2 players the second seat starts with $1 more and nothing else (Dec 19, v7 module: Josh dropped the
-- ★2 and the track step for now).
local SEAT_EXTRA = {
    [2] = {money = {0, 1}},
    [3] = {money = {0, 1, 2}},
}
if SEAT_MONEY_4 then SEAT_EXTRA[4] = {money = SEAT_MONEY_4} end     -- only in a build from a balance tune (--tune)

local function extra(n, kind, i)
    local e = SEAT_EXTRA[n]
    return (e and e[kind] and e[kind][i]) or 0
end

local function seatsFor(n)
    return GAME_SEATS[n]
end

local function scaleTo(o, size)                -- uniform scale so the object is `size` wide
    local w = o.getBoundsNormalized().size.x
    if w > 0 then
        local s = o.getScale()
        local k = size / w
        o.setScale(Vector(s.x * k, s.y * k, s.z * k))
    end
end

-- Goods taken from the supply come out sized to the warehouse cells.
local function sizeCube(o)
    if CUBE_SIZE and o then Wait.frames(function() scaleTo(o, CUBE_SIZE) end, 1) end
end

function onObjectLeaveContainer(container, o)
    for _, g in ipairs(SUPPLY) do
        if container.getGUID() == g then sizeCube(o) end
    end
end

-- Puts every piece back where the layout has it (before setup only).
function relayout()
    if done then return end
    for guid, t in pairs(HOME) do
        local o = obj(guid)
        if o then
            o.setPosition(vec(t.pos))
            o.setRotation(vec(t.rot))
            o.setScale(vec(t.scale))
        end
    end
end

-- ---------------------------------------------------------------- setup

function setupGame(n)
    if done then
        broadcastToAll("The game is already set up. Load the save again to start over.", {1, 0.6, 0.3})
        return
    end
    done = true
    UI.hide("vcSetup")
    local seats = seatsFor(n)
    moveSeated(seats)
    local inGame = {}
    for _, c in ipairs(seats) do inGame[c] = true end

    -- 2 players: 7 bid tokens each (Dec 19); the last one leaves the table
    if n == 2 and TOKENS_2P then
        for _, c in ipairs(seats) do
            local toks = SEAT[c].tokens
            for k = TOKENS_2P + 1, #toks do local o = obj(toks[k]); if o then o.destruct() end end
        end
    end

    -- seats not in the game: their pieces leave the table
    for _, c in ipairs(SEATS) do
        if not inGame[c] then
            local p = SEAT[c]
            for _, g in ipairs(p.tokens) do local o = obj(g); if o then o.destruct() end end
            for _, g in ipairs({p.mat, p.zone, p.money, p.stars, p.pawn}) do
                local o = obj(g); if o then o.destruct() end
            end
        end
    end

    local t1, t2, t3 = obj(CARD_DECKS.tier1), obj(CARD_DECKS.tier2), obj(CARD_DECKS.tier3)
    local start, events = obj(CARD_DECKS.starting), obj(CARD_DECKS.events)
    for _, d in ipairs({t1, t2, t3, start, events}) do d.shuffle() end

    Wait.frames(function()
        -- 2 tier I and 2 tier II cards out of the game, face down, per missing player
        local outPos = onBoard(OUT_LOCAL, 1)
        local down = Vector(0, obj(BOARD).getRotation().y, 180)
        for i = 1, 2 * (4 - n) do
            t1.takeObject({position = outPos + Vector(0, i * 0.2, 0), rotation = down, smooth = false})
            t2.takeObject({position = outPos + Vector(0, i * 0.2 + 1, 0), rotation = down, smooth = false})
        end
        -- hands: 3 starting cards, 2 tier I, 2 tier II each
        for _, c in ipairs(seats) do
            start.deal(3, c)
            t1.deal(2, c)
            t2.deal(2, c)
        end
        -- starting resources: $6, 2 Red, 2 Green in the first warehouse cells, track markers on 5, plus SEAT_EXTRA
        for i, c in ipairs(seats) do
            local p = SEAT[c]
            local m = obj(p.money); if m then m.Counter.setValue(START_MONEY + extra(n, "money", i)) end
            local s = obj(p.stars); if s then s.Counter.setValue(extra(n, "stars", i)) end
            local mat = obj(p.mat)
            local cells = mat.getSnapPoints()
            for k, bag in ipairs({RED, RED, GREEN, GREEN}) do
                local pos = mat.positionToWorld(cells[k].position)
                pos.y = pos.y + 0.6
                obj(bag).takeObject({position = pos, smooth = false, callback_function = sizeCube})
            end
            local pawn = obj(p.pawn)
            if pawn then
                local t, k = TRACK_START_LOCAL[i], extra(n, "track", i)
                pawn.setPosition(onBoard({t[1] + k * TRACK_STEP_LOCAL[1], t[2] + k * TRACK_STEP_LOCAL[2],
                                         t[3] + k * TRACK_STEP_LOCAL[3]}, 0.6))
            end
        end
        local order = table.concat(seats, ", ")
        if n == 2 and TOKENS_2P then broadcastToAll("2 players: " .. TOKENS_2P .. " stake tokens each.", {0.9, 0.9, 0.8}) end
        broadcastToAll("Venture Capital set up for " .. n .. " players. Seat order: " .. order .. ".", {1, 1, 1})
        if SEAT_EXTRA[n] then broadcastToAll("Later seats start with more money to make up for moving later: see their money counters.", {0.9, 0.9, 0.8}) end
        broadcastToAll("1. Keep 2 of your 3 starting cards; the third goes to Out of game, face down.", {0.9, 0.9, 0.8})
        broadcastToAll("2. Keep 1 tier I card (the other goes Out of game) and 1 tier II card (shuffle the other back into its deck).", {0.9, 0.9, 0.8})
        broadcastToAll("3. Put both kept business cards in the Market with a token on each. Your investments track marker stays on 5.", {0.9, 0.9, 0.8})
        broadcastToAll("4. In seat order, each player may take the Actions of their two seeded cards, tier I first. Then flip the first event.", {0.9, 0.9, 0.8})
    end, 10)
end

function setup2() setupGame(2) end
function setup3() setupGame(3) end
function setup4() setupGame(4) end

function onSave()
    return JSON.encode({done = done})
end

function onLoad(saved)
    if saved and saved ~= "" then
        local s = JSON.decode(saved)
        if s and s.done then done = true end
    end
    if done then UI.hide("vcSetup") end
end
