-- Notifi desktop player — hover-reveal control buttons (top-right).
--
-- Two buttons appear only while the cursor is near the top-right corner:
--   • Pin   — toggles `ontop` (always on top of every window)
--   • Mute  — toggles `mute`
-- Both reflect live state (filled/indigo = active) and stay in sync if the
-- properties are changed elsewhere (e.g. from the Notifi dashboard over IPC).

local assdraw = require 'mp.assdraw'

local BTN          = 28     -- button size (osd px)
local GAP          = 8      -- gap between the two buttons
local MARGIN       = 10     -- distance from window edges
local HOVER_W      = 160    -- top-right region (px) that reveals the buttons
local HOVER_H      = 92

local osd_w, osd_h = 0, 0
local mouse = { x = -1, y = -1 }
local pinned = false
local muted  = false

-- Pin is the rightmost button; mute sits to its left.
local function pin_box()
  local x1 = osd_w - MARGIN
  return x1 - BTN, MARGIN, x1, MARGIN + BTN
end
local function mute_box()
  local x1 = osd_w - MARGIN - BTN - GAP
  return x1 - BTN, MARGIN, x1, MARGIN + BTN
end

local function inside(px, py, x0, y0, x1, y1)
  return px >= x0 and px <= x1 and py >= y0 and py <= y1
end
local function near_corner()
  return mouse.x >= (osd_w - HOVER_W) and mouse.x >= 0 and mouse.y >= 0 and mouse.y <= HOVER_H
end

-- Filled circle from 4 cubic bezier arcs.
local K = 0.5523
local function circle(ass, cx, cy, r)
  ass:move_to(cx - r, cy)
  ass:bezier_curve(cx - r, cy - r*K, cx - r*K, cy - r, cx, cy - r)
  ass:bezier_curve(cx + r*K, cy - r, cx + r, cy - r*K, cx + r, cy)
  ass:bezier_curve(cx + r, cy + r*K, cx + r*K, cy + r, cx, cy + r)
  ass:bezier_curve(cx - r*K, cy + r, cx - r, cy + r*K, cx - r, cy)
end

local function button_bg(ass, x0, y0, x1, y1, active, hovered)
  local fill  = active and "F18C63" or "202024"      -- indigo / dark (BGR)
  local alpha = hovered and "0E" or "3A"
  ass:new_event()
  ass:append(string.format("{\\bord1\\3c&H101014&\\3a&H40&\\1c&H%s&\\1a&H%s&}", fill, alpha))
  ass:pos(0, 0); ass:draw_start()
  ass:round_rect_cw(x0, y0, x1, y1, 7)
  ass:draw_stop()
end

local function shape(ass, col, alpha)
  ass:new_event()
  ass:append(string.format("{\\bord0\\1c&H%s&\\1a&H%s&}", col, alpha or "10"))
  ass:pos(0, 0); ass:draw_start()
end

-- Pushpin: round tack head + needle.
local function draw_pin(ass, cx, cy)
  shape(ass, "FFFFFF")
  circle(ass, cx, cy - 2, 5)
  ass:draw_stop()
  shape(ass, "FFFFFF")
  ass:move_to(cx - 2, cy + 1.5)
  ass:line_to(cx + 2, cy + 1.5)
  ass:line_to(cx, cy + 9)
  ass:draw_stop()
end

-- Speaker; with a red slash when muted, a sound-wave crescent when not.
local function draw_speaker(ass, cx, cy, is_muted)
  shape(ass, "FFFFFF")
  ass:move_to(cx - 8, cy - 3)
  ass:line_to(cx - 8, cy + 3)
  ass:line_to(cx - 4, cy + 3)
  ass:line_to(cx + 1, cy + 8)
  ass:line_to(cx + 1, cy - 8)
  ass:line_to(cx - 4, cy - 3)
  ass:draw_stop()

  if is_muted then
    shape(ass, "3B3BE0", "08")   -- red diagonal slash (BGR)
    ass:move_to(cx - 9, cy - 8)
    ass:line_to(cx - 6.5, cy - 9.5)
    ass:line_to(cx + 10, cy + 8)
    ass:line_to(cx + 7.5, cy + 9.5)
    ass:draw_stop()
  else
    shape(ass, "FFFFFF", "28")   -- sound-wave crescent
    ass:move_to(cx + 4, cy - 4)
    ass:bezier_curve(cx + 6.5, cy - 2, cx + 6.5, cy + 2, cx + 4, cy + 4)
    ass:line_to(cx + 5.5, cy + 4)
    ass:bezier_curve(cx + 8, cy + 2, cx + 8, cy - 2, cx + 5.5, cy - 4)
    ass:draw_stop()
  end
end

local function draw()
  local ass = assdraw.ass_new()
  if osd_w > 0 and near_corner() then
    local px0, py0, px1, py1 = pin_box()
    button_bg(ass, px0, py0, px1, py1, pinned, inside(mouse.x, mouse.y, px0, py0, px1, py1))
    draw_pin(ass, (px0 + px1) / 2, (py0 + py1) / 2)

    local mx0, my0, mx1, my1 = mute_box()
    button_bg(ass, mx0, my0, mx1, my1, muted, inside(mouse.x, mouse.y, mx0, my0, mx1, my1))
    draw_speaker(ass, (mx0 + mx1) / 2, (my0 + my1) / 2, muted)
  end
  mp.set_osd_ass(osd_w > 0 and osd_w or 1280, osd_h > 0 and osd_h or 720, ass.text)
end

mp.observe_property("osd-dimensions", "native", function(_, d)
  if d and d.w and d.w > 0 then osd_w, osd_h = d.w, d.h; draw() end
end)
mp.observe_property("mouse-pos", "native", function(_, m)
  if m then mouse.x = m.x or -1; mouse.y = m.y or -1; draw() end
end)
mp.observe_property("ontop", "bool", function(_, v)
  if v ~= nil then pinned = v; draw() end
end)
mp.observe_property("mute", "bool", function(_, v)
  if v ~= nil then muted = v; draw() end
end)

mp.add_forced_key_binding("MBTN_LEFT", "notifi_btn_click", function()
  if osd_w <= 0 or not near_corner() then return end
  local px0, py0, px1, py1 = pin_box()
  local mx0, my0, mx1, my1 = mute_box()
  if inside(mouse.x, mouse.y, px0, py0, px1, py1) then
    pinned = not pinned
    mp.set_property_bool("ontop", pinned)
    mp.osd_message(pinned and "Pinned — always on top" or "Unpinned", 1)
    draw()
  elseif inside(mouse.x, mouse.y, mx0, my0, mx1, my1) then
    muted = not muted
    mp.set_property_bool("mute", muted)
    mp.osd_message(muted and "Muted" or "Unmuted", 1)
    draw()
  end
end)
