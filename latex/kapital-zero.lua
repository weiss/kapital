-- The old-style zero of Crimson Pro Italic 1.004 is drawn upright; until this
-- is fixed, shear it around its vertical centre by 10°, about the slant of the
-- round italic forms (the italic angle is 12°).

local HLIST, VLIST = node.id('hlist'), node.id('vlist')
local GLYPH, KERN, WHATSIT = node.id('glyph'), node.id('kern'), node.id('whatsit')
local SAVE = node.subtype('pdf_save')
local MATRIX = node.subtype('pdf_setmatrix')
local RESTORE = node.subtype('pdf_restore')
local SLANT = math.tan(math.rad(10))

local targets = {}

local function zeros(fid)
  if targets[fid] == nil then
    local f = font.getfont(fid)
    local file = f and (f.filename or ''):lower() or ''
    local slots = false
    if file:find('crimsonpro-italic', 1, true) then
      for _, name in ipairs({ 'zero.osf', 'zero.tosf' }) do
        local slot = luaotfload.aux.slot_of_name(fid, name)
        if slot then
          slots = slots or {}
          slots[slot] = true
        end
      end
    end
    targets[fid] = slots
  end
  return targets[fid]
end

local function new(id, subtype, field, value)
  local n = node.new(id, subtype)
  if field then
    n[field] = value
  end
  return n
end

local function process(head, parent)
  local n = head
  while n do
    local nxt = n.next
    if n.id == HLIST or n.id == VLIST then
      if n.list then
        n.list = process(n.list, n)
      end
    elseif n.id == GLYPH and parent.id == HLIST then
      local slots = zeros(n.font)
      if slots and slots[n.char] then
        local w = node.rangedimensions(parent, n, nxt)
        local dx = -math.floor(n.height * SLANT / 2 + 0.5)
        head = node.remove(head, n)
        n.prev, n.next = nil, nil
        local inner = node.insert_before(n, n, new(KERN, 1, 'kern', dx))
        local box = new(HLIST, nil, 'list', inner)
        box.width = 0
        box.dir = 'TLT'
        for _, m in ipairs({
          new(WHATSIT, SAVE),
          new(WHATSIT, MATRIX, 'data', string.format('1 0 %.4f 1', SLANT)),
          box,
          new(WHATSIT, RESTORE),
          new(KERN, 1, 'kern', w),
        }) do
          head = node.insert_before(head, nxt, m)
        end
      end
    end
    n = nxt
  end
  return head
end

luatexbase.add_to_callback('pre_shipout_filter', function(box)
  box.list = process(box.list, box)
  return box
end, 'kapital_zero')
