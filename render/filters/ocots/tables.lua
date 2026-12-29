-- The tables of the slides in PDF. Pandoc gives a table the whole width as soon as a line of its
-- source is long, whatever its cells hold, and draws a rule above and below it even when it has
-- no header.

local helpers = require("ocots.helpers")

-- The characters of a row that fit on a slide for sure: a longer row keeps the widths of pandoc,
-- whose columns fold their text.
local NARROW = 60

local function rows_of(t)
  local rows = pandoc.List()  -- a new list: pandoc.List(x) would be x itself
  rows:extend(t.head.rows)
  for _, body in ipairs(t.bodies) do
    rows:extend(body.head)
    rows:extend(body.body)
  end
  rows:extend(t.foot.rows)
  return rows
end

-- A cell on one line: a paragraph, without a line break.
local function on_one_line(cell)
  if #cell.contents == 0 then return true end
  local b = cell.contents[1]
  if #cell.contents > 1 or (b.t ~= "Plain" and b.t ~= "Para") then return false end
  local breaks = false
  b:walk({ LineBreak = function() breaks = true end })
  return not breaks
end

-- Whether every row fits on a line: the widest cell of each column, side by side.
local function is_narrow(t)
  local widths = {}
  for _, row in ipairs(rows_of(t)) do
    for i, cell in ipairs(row.cells) do
      if cell.col_span > 1 or not on_one_line(cell) then return false end
      widths[i] = math.max(widths[i] or 0, utf8.len(pandoc.utils.stringify(cell.contents)))
    end
  end
  local total = 0
  for _, w in pairs(widths) do total = total + w end
  return total <= NARROW
end

local function has_header(t)
  for _, row in ipairs(t.head.rows) do
    for _, cell in ipairs(row.cells) do
      if #cell.contents > 0 then return true end
    end
  end
  return false
end

-- A narrow table has the width of its text; one without a header has no rule.
local function slide_table(t)
  if is_narrow(t) then
    for i, spec in ipairs(t.colspecs) do t.colspecs[i] = { spec[1], nil } end
  end
  if has_header(t) then return t end
  local tex = pandoc.write(pandoc.Pandoc({ t }), "latex")  -- without the template of the document
  tex = tex:gsub("\\toprule\\noalign{}\n", ""):gsub("\\bottomrule\\noalign{}\n", "")
  return helpers.latexb(tex)
end

return {
  slide_table = slide_table,
}
