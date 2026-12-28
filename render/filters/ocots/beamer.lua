-- The slides in PDF.

local state = require("ocots.state")
local helpers = require("ocots.helpers")
local bricks = require("ocots.bricks")

local latex, latexb, wrap = helpers.latex, helpers.latexb, helpers.wrap
local inlines_to_latex = helpers.inlines_to_latex
local brick_of = bricks.brick_of

-- The slides in PDF (beamer, the template ocots): the slides written on their own, as
-- slide_blocks makes them for reveal.js, put into the environments of the template: a title
-- page per chapter, a transition per section, \begin{slide}{section}{title} per slide; a
-- pause (. . .) and the answer of an invite or a flash question become \pause.
local function is_pause(b)
  return b.t == "Para" and pandoc.utils.stringify(b) == ". . ."
end

local function beamer_inner(blocks)
  local out = pandoc.List()
  for _, b in ipairs(blocks) do
    if is_pause(b) then
      out:insert(latexb("\\pause"))
    elseif b.t == "Div" and b.classes:includes("ocots-answer") then
      out:insert(latexb("\\pause"))
      out:extend(beamer_inner(b.content))
    elseif b.t == "Div" and b.classes:includes("ocots-invite-prompt") then
      out:extend(wrap(latexb("\\begin{center}\\Large\\bfseries\\color{\\ocotscolor{emph-b}}"),
                      b.content, latexb("\\end{center}")))
    elseif b.t == "Div" and b.classes:includes("ocots-opening") then
      out:extend(wrap(latexb("\\vfill\\begin{center}\\large"), beamer_inner(b.content),
                      latexb("\\end{center}\\vfill")))
    elseif b.t == "Div" and b.classes:includes("ocots-activities") then
      -- a footnote without a mark: it is about the slide
      local note = pandoc.List({ latex("{\\renewcommand{\\thefootnote}{}\\footnotetext{") })
      note:extend(b.content[1].content)
      note:insert(latex("}}"))
      out:insert(pandoc.Plain(note))
    elseif b.t == "Div" and b.classes:includes("ocots-proof-poly") then
      out:insert(pandoc.Para({ pandoc.Emph(pandoc.utils.stringify(b)) }))
    elseif b.t == "Div" and b.classes:includes("ocots-slide-brick") then
      b.identifier = ""  -- an anchor would open an empty line under the title
      out:insert(b)
    elseif b.t == "Div" and not brick_of(b) then
      if b.classes:includes("ocots-flash") then
        out:insert(latexb("\\addvspace{\\medskipamount}"))  -- paragraphs touch on a slide
      end
      b.content = beamer_inner(b.content)
      out:insert(b)
    else
      out:insert(b)
    end
  end
  return out
end

-- The label of the figure that a block of a slide is, if it is one.
local function figure_of(b)
  if b.t ~= "Div" then return nil end
  if b.classes:includes("ocots-slide-brick") and #b.content == 1 then return figure_of(b.content[1]) end
  local label = brick_of(b)
  return label and label:match("^fig:") and label or nil
end

-- The figures alone on their slide, under its title: figures.lua makes them larger.
local function find_figures_alone(blocks)
  for i, b in ipairs(blocks) do
    local label = figure_of(b)
    local before, after = blocks[i - 1], blocks[i + 1]
    if label then
      state.figures_alone[label] = before ~= nil and before.t == "Header"
        and (after == nil or after.t == "Header" or after.t == "HorizontalRule")
    end
  end
end

local function beamer_blocks(blocks)
  find_figures_alone(blocks)
  local out = pandoc.List()
  local open = false
  local function close()
    if open then out:insert(latexb("\\end{slide}")) end
    open = false
  end
  for _, b in ipairs(blocks) do
    if b.t == "Header" and b.level == 1 and not b.classes:includes("ocots-slide-section") then
      close()
      local r = state.entries[b.identifier:gsub("^slides%-", ""):gsub("%-", ":", 1)]
      local title = pandoc.List()
      for _, x in ipairs(b.content) do
        if not (x.t == "Span" and x.classes:includes("ocots-secnum")) then title:insert(x) end
      end
      out:insert(latexb("\\slidechapter{" .. (r and r.number or "0") .. "}{"
                        .. inlines_to_latex(title) .. "}\n\\slidetitlepage"))
    elseif b.t == "Header" and b.level == 1 then
      close()
      out:insert(latexb("\\begin{slide}\n\\vfill\\begin{center}\\Large\\bfseries "
                        .. inlines_to_latex(b.content) .. "\\end{center}\\vfill\n\\end{slide}"))
    elseif b.t == "HorizontalRule" then
      close()
      out:insert(latexb("\\begin{slide}"))
      open = true
    elseif b.t == "Header" then
      close()
      local crumb, title = "", pandoc.List()
      for _, x in ipairs(b.content) do
        if x.t == "Span" and x.classes:includes("ocots-slide-crumb") then
          crumb = inlines_to_latex(x.content) .. crumb
        elseif x.t == "Span" and x.classes:includes("ocots-slide-activities") then
          crumb = crumb .. (crumb ~= "" and "\\quad " or "") .. inlines_to_latex(x.content)
        elseif x.t == "Span" and x.classes:includes("ocots-bonus") then
          title:insert(latex("\\hfill{\\normalsize\\emphB{" .. inlines_to_latex(x.content) .. "}}"))
        else
          title:insert(x)
        end
      end
      out:insert(latexb("\\begin{slide}{" .. crumb .. "}{" .. inlines_to_latex(title) .. "}"))
      open = true
    elseif not open and b.t == "RawBlock" then
      out:insert(b)  -- before the chapter: a setting, not a slide
    else
      if not open then  -- content before any slide: a slide without title
        out:insert(latexb("\\begin{slide}"))
        open = true
      end
      out:extend(beamer_inner({ b }))
    end
  end
  close()
  return out
end

return {
  beamer_blocks = beamer_blocks,
}
