-- The shared macros of the course (content/macros.tex), in each format: expanded in the
-- notebooks, given to MathJax in the pages and the slides; and what MathJax is told besides.
--
-- The KaTeX of VS Code and of JupyterLab renders each cell alone, and a cell of \newcommand does
-- not reach the others. A notebook has thus no macro of its own: \abs{x} is written out.

local state = require("ocots.state")

-- The group {...} that starts at i (balanced braces): its content and the index after it.
local function read_group(s, i)
  local depth, j = 0, i
  while j <= #s do
    local c = s:sub(j, j)
    if c == "\\" then
      j = j + 1
    elseif c == "{" then
      depth = depth + 1
    elseif c == "}" then
      depth = depth - 1
      if depth == 0 then return s:sub(i + 1, j - 1), j + 1 end
    end
    j = j + 1
  end
  return s:sub(i + 1), #s + 1
end

local function read_macros(path)
  local f = io.open(path, "r")
  if not f then return nil end
  local text = f:read("a"):gsub("%%[^\n]*", "")
  f:close()
  local macros, i = {}, 1
  while true do
    local _, e = text:find("\\%a*command%*?%s*", i)
    if not e then break end
    local name, j = read_group(text, e + 1)
    local n = 0
    local k, l = text:match("^%s*%[(%d)%]()", j)
    if k then n, j = tonumber(k), l end
    j = text:find("{", j, true)
    local body
    body, i = read_group(text, j)
    macros[name:gsub("^%s*\\", ""):gsub("%s+$", "")] = { n = n, body = body }
  end
  return macros
end

local function expand_macros(text)
  for _ = 1, 10 do  -- a macro may use another
    local out, i, changed = {}, 1, false
    while true do
      local s, e, name = text:find("\\(%a+)", i)
      if not s then
        out[#out + 1] = text:sub(i)
        break
      end
      out[#out + 1] = text:sub(i, s - 1)
      local m = state.notebook_macros[name]
      if m then
        local args, j = {}, e + 1
        for k = 1, m.n do
          j = text:find("%S", j) or #text + 1
          if text:sub(j, j) == "{" then
            args[k], j = read_group(text, j)
          else
            args[k], j = text:sub(j, j), j + 1
          end
        end
        local body = m.body:gsub("#(%d)", function(d) return args[tonumber(d)] or "" end)
        -- a control word at the end must not run into a letter that follows
        if body:match("\\%a+$") and text:sub(j, j):match("%a") then body = body .. " " end
        out[#out + 1] = "{" .. body .. "}"
        i, changed = j, true
      else
        out[#out + 1] = text:sub(s, e)
        i = e + 1
      end
    end
    text = table.concat(out)
    if not changed then break end
  end
  return text
end

-- Shared macros: \providecommand in content/macros.tex; MathJax receives them
-- as \newcommand, in a hidden block at the top of the page.
local function macros_text(path)
  local f = io.open(path, "r")
  if not f then return nil end
  local text = f:read("a"):gsub("%%[^\n]*", ""):gsub("\\providecommand", "\\newcommand")
  f:close()
  return text
end

local function macros_block(text)
  return pandoc.Div({ pandoc.Para({ pandoc.Math("DisplayMath", text) }) },
                    { style = "display:none", class = "ocots-macros" })
end

-- reveal.js makes a slide of what comes before the first title: the block of the macros goes
-- before the slides, at the beginning of the body of the page.
local function macros_before_slides(text)
  local escaped = text:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;")
  quarto.doc.include_text("before-body",
    '<div class="ocots-macros" style="display:none">\\[' .. escaped .. '\\]</div>')
end

-- Where MathJax may cut an inline formula (render/assets/inline-breaks.js). In the slides, after
-- the settings of mathjax_hub_for_slides, which this script completes.
local function inline_breaks()
  -- beside this module, not PANDOC_SCRIPT_FILE: Quarto runs the filter from a script of its own
  local here = debug.getinfo(1, "S").source:match("^@(.*)/") or "."
  local f = assert(io.open(here .. "/../../assets/inline-breaks.js", "r"))
  local script = f:read("a")
  f:close()
  quarto.doc.include_text("in-header", "<script>\n" .. script .. "</script>")
end

return {
  inline_breaks = inline_breaks,
  read_macros = read_macros,
  expand_macros = expand_macros,
  macros_text = macros_text,
  macros_block = macros_block,
  macros_before_slides = macros_before_slides,
}
