-- The figures, printed and interactive, and how they were made. Everything comes from
-- numbering.json (computed from the label by the assembler): the pgfplots source, the data and
-- the scripts that write them, and the interactive version.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local bricks = require("ocots.bricks")

local is_latex = state.is_latex
local latexb, html, wrap, concat = helpers.latexb, helpers.html, helpers.wrap, helpers.concat
local inlines_to_latex, read_file = helpers.inlines_to_latex, helpers.read_file
local impose = helpers.impose
local tabs = bricks.tabs

-- The making-of of a figure (#63): a small button "Behind the scenes" at the bottom right of the
-- figure (design-tokens places it), which unfolds under the caption, in the order of the
-- work: the experiment that wrote the data, the data, the code that draws the figure, the
-- shown version first. Closed, and not opened by "Expand all" (not an ocots-fold). The HTML
-- is a contract with design-tokens (tests/fixtures/figure-making-of.html there).
local function source(path, lang)
  return { pandoc.Para({ pandoc.Code(path) }),
           pandoc.CodeBlock(read_file(path):gsub("\n+$", ""), { class = lang }) }
end

local function making_of_part(title, blocks)
  return pandoc.Div(concat({ html('<p class="ocots-making-of-title">' .. title .. "</p>") }, blocks),
                    { class = "ocots-making-of-part" })
end

local function csv_rows(path)
  local n = -1  -- the first line names the columns
  for line in read_file(path):gmatch("[^\n]+") do
    if line:match("%S") then n = n + 1 end
  end
  return math.max(n, 0)
end

-- "1 row", "3 rows": the singular is its own string, so that each language words it
local function rows_text(n)
  return (S[n == 1 and "row" or "rows"]:gsub("{n}", tostring(n)))
end

local function making_of(fig, interactive_shown)
  local parts = pandoc.List()
  if #fig.scripts == 0 then
    -- the assembler pairs them: data come from a script, a script writes data
    parts:insert(html('<p class="ocots-making-of-none">' .. S["no-data"] .. "</p>"))
  else
    local scripts = pandoc.List()
    for _, s in ipairs(fig.scripts) do scripts:extend(source(s, "julia")) end
    parts:insert(making_of_part(S.experiment, scripts))
    local items = {}
    for _, d in ipairs(fig.data) do
      local name = d:match("([^/]+)$")
      table.insert(items, '<li><a href="generated/' .. d .. '" download>' .. name .. "</a> "
        .. '<span class="ocots-making-of-rows">' .. rows_text(csv_rows(d))
        .. "</span></li>")
    end
    parts:insert(making_of_part(S["data-title"],
      { html('<ul class="ocots-making-of-data">' .. table.concat(items) .. "</ul>") }))
  end
  local drawing
  if interactive_shown then
    drawing = { tabs({ [S["drawing-interactive"]] = source(fig.ojs, "js"),
                       [S["drawing-printed"]] = source(fig.tex, "latex") },
                     { S["drawing-interactive"], S["drawing-printed"] }, "drawing") }
  else
    drawing = source(fig.tex, "latex")
  end
  parts:insert(making_of_part(S.drawing, drawing))
  return wrap(html('<details class="ocots-making-of"><summary>' .. S["making-of"] .. "</summary>"),
              { pandoc.Div(parts, { class = "ocots-making-of-body" }) }, html("</details>"))
end

local function figure_name(v) return S[v] or v end

local function render_figure(div, label, shown)
  local e = state.entries[label]
  local fig = state.bricks[label].figure
  -- the part of the height of the slide that its inclusion asks for, in percent
  local height = state.view == "slides" and state.figure_heights[label] or nil
  local caption = div.content[1] and div.content[1].content or {}
  if is_latex then
    local name = fig.tex:match("([^/]+)%.tex$")
    -- on a slide, the part of the height that leaves room for its caption, and for the text when
    -- there is some (\\ocotsslidefigure, slides.latex), unless its inclusion gives the height
    local input = "\\ocotsfigure{" .. name .. "}"
    if state.view == "slides" then
      local part = height and string.format("%.2f", height / 100)
                   or (state.figures_alone[label] and "0.6" or "0.4")
      input = "\\ocotsslidefigure{" .. part .. "}{" .. input .. "}"
    end
    return { impose(e), latexb("\\begin{figure}[ht!]\n\\centering\n" .. input ..
      "\n\\caption{" .. inlines_to_latex(caption) .. "}\n\\label{" .. label .. "}\n\\end{figure}") }
  end
  local views = {}
  for _, v in ipairs(shown) do
    if v == "static" then
      local svg = "generated/" .. fig.tex:match("([^/]+)%.tex$") .. ".svg"
      -- on the site, a click opens the figure in the lightbox of Quarto (class lightbox),
      -- at the size of the screen (ocots-style, ocots-site.scss); not on a slide
      local classes = state.view == "slides" and "ocots-figure-img" or "ocots-figure-img lightbox"
      views[v] = { pandoc.Plain({ pandoc.Image({}, svg, "", { class = classes }) }) }
    else
      local blocks = state.interactive[label]
      if not blocks then error("ocots.lua: no interactive cells for " .. label) end
      state.interactive[label] = nil  -- the compiled cells can be shown only once
      views[v] = { pandoc.Div(blocks, { class = "ocots-interactive" }) }
    end
  end
  local body
  if #shown > 1 then
    local names, named = {}, {}
    for _, v in ipairs(shown) do
      table.insert(names, figure_name(v)); named[figure_name(v)] = views[v]
    end
    body = { tabs(named, names, "figure") }
  else
    body = views[shown[1]]
  end
  local shows_interactive = false
  for _, v in ipairs(shown) do shows_interactive = shows_interactive or v == "interactive" end
  local cap = pandoc.Plain(concat({ pandoc.Strong("Figure " .. e.number .. "."), pandoc.Space() },
                                  caption))
  local out = concat(body, { pandoc.Div({ cap }, { class = "ocots-caption" }) },
                     state.view == "slides" and {} or making_of(fig, shows_interactive))
  if height and not shows_interactive then  -- read by ocots-style, ocots-slides.scss
    return pandoc.Div(out, { id = label, class = "ocots-figure ocots-figure-sized",
                             style = "--figure-height: " .. height })
  end
  return pandoc.Div(out, { id = label, class = "ocots-figure" })
end

return {
  render_figure = render_figure,
}
