-- The Lean of a statement: its badge, its declarations, the sentences about them.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")

local concat = helpers.concat

local function lean_version() return (state.lean_setting.toolchain:gsub("^.*:", "")) end

-- A sentence of lang.py (Markdown), its {fields} filled with Markdown.
local function lean_text(key, fields)
  local text = S[key]:gsub("{(%w+)}", fields)
  return pandoc.read(text, "markdown-smart").blocks[1].content
end

local function code_list(names)
  local out = {}
  for _, n in ipairs(names) do table.insert(out, "`" .. n .. "`") end
  return table.concat(out, ", ")
end

local function explorer_id(target) return "explorer-" .. target:gsub(":", "-") end

-- The badge of a statement or of an example: on the site, a link to the block "Explorer" of the
-- statement, opened on it (the script of design-tokens, assets/explorer.html).
local function lean_badge_html(label, lean)
  local attrs = 'class="ocots-lean-badge" title="' .. S[lean.note and "lean-badge-note" or "lean-badge"] .. '"'
  local text = "Lean" .. (lean.note and "*" or "")
  if state.view ~= "site" then return "<span " .. attrs .. ">" .. text .. "</span>" end
  return "<a " .. attrs .. ' href="#' .. explorer_id(state.bricks[label].of or label)
         .. '" data-explorer-item="' .. label .. '">' .. text .. "</a>"
end

-- The Lean of an entry of the block "Explorer": the note, then the code of each declaration, or
-- its part "statement" or "proof". A declaration that has not the two apart (a definition) is
-- whole in the statement. Nothing to show: nil.
local function lean_pane(lean, note, part)
  local out = pandoc.List()
  if note then
    out:insert(pandoc.Div(concat({ pandoc.Para({ pandoc.Strong(S["lean-difference"]) }) },
                                 note), { class = "ocots-lean-note" }))
  end
  local found = false
  for _, d in ipairs(lean.declarations) do
    local code = part and d[part] or (part ~= "proof" and d.code) or nil
    if code then
      found = true
      out:insert(pandoc.Para(concat({ pandoc.Code(d.name), pandoc.Str(" · ") }, lean_text("lean-lines",
        { file = "`" .. d.file .. "`", first = math.floor(d.first), last = math.floor(d.last) }))))
      out:insert(pandoc.CodeBlock(code:gsub("^%s+", ""), { class = "lean" }))
    end
  end
  if not found then return nil end
  out:insert(pandoc.Div({ pandoc.Plain(lean_text("lean-checked",
    { axioms = code_list(state.lean_setting.axioms), lean = lean_version(), mathlib = state.lean_setting.mathlib })) },
    { class = "ocots-code-data" }))
  return out
end

return {
  lean_version = lean_version,
  lean_text = lean_text,
  code_list = code_list,
  explorer_id = explorer_id,
  lean_badge_html = lean_badge_html,
  lean_pane = lean_pane,
}
