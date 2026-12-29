-- The slides: a title slide per part and section, then one slide per brick shown, titled
-- by its subsection, under the title of its part or section in small (as the slides of the
-- template), with a link to the brick on the site. Everything else is left out.
--
-- The slides written on their own (a slides file of a chapter, tools/assembler/assembler/
-- slides.py): # the chapter, ## a section, ### a slide; their bricks are included from the
-- course, ::: {include="label" proof="..." height="..."}, and keep their number; ::: opening, invite,
-- flash, skills, idea and {simplifies="label"} are the recurring elements of the slides.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local bricks = require("ocots.bricks")
local course = require("ocots.course")
local quiz = require("ocots.quiz")

local is_latex = state.is_latex
local latexb, wrap, concat = helpers.latexb, helpers.wrap, helpers.concat
local inlines_to_latex, slide_id = helpers.inlines_to_latex, helpers.slide_id
local point_after, lead_words = helpers.point_after, helpers.lead_words
local brick_of, qed_here = bricks.brick_of, bricks.qed_here
local course_blocks = course.course_blocks
local quiz_flash = quiz.quiz_flash

-- The brick that an inclusion (::: {include="..."}) asks for, and its proof.
local function included(div)
  local label, proof = div.attributes["include"], div.attributes["proof"]
  local height = (div.attributes["height"] or ""):match("^(%d+)%%$")
  if height then state.figure_heights[label] = tonumber(height) end
  local file = state.entries[label] and state.entries[label].file
  if not file then error("ocots.lua: the slides include " .. label .. ", which has no file") end
  local brick, proof_div
  for _, x in ipairs(course_blocks(file)) do
    if x.t == "Div" and x.identifier == label then brick = x end
    if x.t == "Div" and x.attributes["proof-of"] == label then proof_div = x end
  end
  if not brick then error("ocots.lua: " .. label .. " is not in content/" .. file) end
  if proof == "poly" then
    local e = state.entries[label]
    proof_div = pandoc.Para({ pandoc.Str(point_after(S.proof)), pandoc.Space(),
                              pandoc.Link(S["proof-in-poly"], e.page .. "#" .. label) })
    proof_div = pandoc.Div({ proof_div }, { class = "ocots-proof-poly" })
  elseif not proof then
    proof_div = nil
  end
  return pandoc.Div({ brick }, { id = slide_id(label), class = "ocots-slide-brick" }), proof_div
end

local function lead(blocks, words, class)
  return pandoc.Div(lead_words(point_after(words), blocks), { class = class })
end

local expand_slide

-- A simpler statement written on the slides: a box of the kind of the statement it
-- simplifies, unnumbered, saying of which one it is a special case.
local function simplified(div, target)
  local e = state.entries[target]
  local title, body = nil, pandoc.List()
  for _, b in ipairs(div.content) do
    if b.t == "Header" and not title then title = b.content else body:insert(b) end
  end
  if is_latex then  -- the unnumbered box of the template, the statement it simplifies in its title
    local t = (title and (inlines_to_latex(title) .. " ") or "") .. "(" .. S["special-case"] .. " "
              .. e.name .. "~" .. e.number .. ")"
    local kind = state.bricks[target].kind
    return pandoc.Div(wrap(latexb("\\begin{" .. kind .. "*}{" .. t .. "}"), expand_slide(body),
                           latexb("\\end{" .. kind .. "*}")))
  end
  local head = pandoc.List({ pandoc.Strong(title and point_after(e.name) or e.name) })
  if title then head:extend({ pandoc.Space(), pandoc.Span(title, { class = "ocots-box-name" }) }) end
  head:extend({ pandoc.Space(), pandoc.Span(concat({ pandoc.Str("(" .. S["special-case"]), pandoc.Space() },
    { pandoc.Link(e.name .. " " .. e.number, e.page .. "#" .. target) }, { pandoc.Str(")") }),
    { class = "ocots-special-case" }) })
  return pandoc.Div({ pandoc.Div({ pandoc.Plain(head) }, { class = "ocots-box-title" }),
                      pandoc.Div(expand_slide(body), { class = "ocots-box-body" }) },
                    { class = "ocots-box ocots-" .. state.bricks[target].kind .. " ocots-simplified" })
end

-- An invite or a flash question: what is asked, then, after a pause, its answer (its
-- ::: answer divs and the proofs of the statements it includes).
local function asked(div, class, words)
  local shown, answer = pandoc.List(), pandoc.List()
  for _, b in ipairs(div.content) do
    if b.t == "Div" and b.classes:includes("answer") then
      answer:extend(expand_slide(b.content))
    elseif b.t == "Div" and b.attributes["include"] then
      local brick, proof = included(b)
      shown:insert(brick)
      if proof then answer:insert(proof) end
    else
      shown:extend(expand_slide({ b }))
    end
  end
  local out = pandoc.List()
  if class == "ocots-invite" and #shown > 0 and shown[1].t == "Para" then
    out:insert(pandoc.Div({ table.remove(shown, 1) }, { class = "ocots-invite-prompt" }))
  end
  out:extend(shown)
  if words then out = pandoc.List({ lead(out, words, "ocots-flash-body") }) end
  if #answer > 0 then out:insert(lead(answer, S.answer, "fragment ocots-answer")) end
  return pandoc.Div(out, { class = class })
end

expand_slide = function(blocks)
  local out = pandoc.List()
  for _, b in ipairs(blocks) do
    if b.t ~= "Div" then
      out:insert(b)
    elseif b.attributes["include"] then
      local brick, proof = included(b)
      out:insert(brick)
      if proof then out:insert(proof) end
    elseif b.attributes["simplifies"] then
      out:insert(simplified(b, b.attributes["simplifies"]))
    elseif b.classes:includes("idea") then
      local content = expand_slide(b.content)
      if is_latex then  -- composed as a proof (indentation and closing square, #65)
        out:extend(wrap(latexb("\\begin{proof}[" .. S.idea .. "]"), qed_here(content),
                        latexb("\\end{proof}")))
      else
        out:insert(lead(content, S.idea, "ocots-idea"))
      end
    elseif b.classes:includes("invite") then
      out:insert(asked(b, "ocots-invite"))
    elseif b.classes:includes("quiz") then
      out:insert(asked(quiz_flash(b), "ocots-flash", S.flash))
    elseif b.classes:includes("flash") then
      out:insert(asked(b, "ocots-flash", S.flash))
    else
      b.content = expand_slide(b.content)
      out:insert(b)
    end
  end
  return out
end

local function source_slides(blocks)
  local out = pandoc.List()
  local chapter, section = "", ""
  local outline = pandoc.List()
  for _, b in ipairs(blocks) do
    if b.t == "Header" and b.level == 2 then outline:insert({ pandoc.Plain(b.content) }) end
  end
  local function slide(title, attr)
    local t = pandoc.List()
    local crumb = section ~= "" and section or chapter
    if crumb ~= "" then t:insert(pandoc.Span({ pandoc.Str(crumb) }, { class = "ocots-slide-crumb" })) end
    t:extend(title)
    out:insert(pandoc.Header(2, t, attr))
  end
  for _, b in ipairs(blocks) do
    if b.t == "Header" and b.level == 1 then
      local r = state.entries[b.identifier]
      chapter = pandoc.utils.stringify(b.content)
      section = ""
      local content = pandoc.List(b.content)
      if r then content:insert(1, pandoc.Span(r.number, { class = "ocots-secnum" })) end
      out:insert(pandoc.Header(1, content, { id = "slides-" .. b.identifier:gsub(":", "-") }))
    elseif b.t == "Header" and b.level == 2 then
      section = pandoc.utils.stringify(b.content)
      out:insert(pandoc.Header(1, b.content, { class = "ocots-slide-section" }))
    elseif b.t == "Header" then
      local title = pandoc.List(b.content)
      if b.classes:includes("bonus") then
        title:insert(pandoc.Span({ pandoc.Str(S.bonus) }, { class = "ocots-bonus" }))
      end
      slide(title, { class = b.classes:includes("bonus") and "ocots-bonus-slide" or nil })
    elseif b.t == "RawBlock" and chapter == "" then
      -- before the chapter, what shows nothing makes no slide: a comment is left out, and the
      -- settings of the PDF stay out of its slides (beamer.lua)
      if is_latex and b.format:match("tex$") then out:insert(b) end
    elseif b.t == "Div" and b.classes:includes("opening") then
      out:insert(pandoc.HorizontalRule())
      out:insert(pandoc.Div(expand_slide(b.content), { class = "ocots-opening" }))
      if #outline > 0 then
        slide({ pandoc.Str(S.outline) })
        out:insert(pandoc.BulletList(outline))
      end
    elseif b.t == "Div" and b.classes:includes("skills") then
      slide({ pandoc.Str(S.skills) }, { class = "ocots-skills-slide" })
      out:insert(pandoc.Div(expand_slide(b.content), { class = "ocots-skills" }))
    else
      out:extend(expand_slide({ b }))
    end
  end
  return out
end

local function slide_blocks(blocks)
  local out = pandoc.List()
  local context, crumb = "", ""
  for _, b in ipairs(blocks) do
    if b.t == "Div" and b.classes:includes("ocots-slides-source") then
      out:extend(source_slides(b.content))
    elseif b.t == "Header" then
      local r = state.entries[b.identifier]
      if b.level == 1 then
        out:insert(b)
        context = pandoc.utils.stringify(b.content)
        crumb = context
      elseif b.level == 2 then
        context = (r and (r.number .. " ") or "") .. pandoc.utils.stringify(b.content)
      end
    elseif b.t == "Div" then
      local label = brick_of(b)
      local d = label and state.decisions[label]
      if d and not d.omit then
        local r = state.entries[label] or state.entries[label:gsub("^proof:", "")]
        local site = r and (r.page .. "#" .. (state.entries[label] and label or label:gsub("^proof:", ""))) or ""
        local title = pandoc.List()
        if crumb ~= "" and crumb ~= context then
          title:insert(pandoc.Span({ pandoc.Str(crumb) }, { class = "ocots-slide-crumb" }))
        end
        title:insert(pandoc.Str(context))
        title:insert(pandoc.RawInline("html", '<a class="ocots-site-link" href="' .. site
                                      .. '" title="' .. S["on-site"] .. '">site</a>'))
        out:insert(pandoc.Header(2, title, { id = slide_id(label) }))
        out:insert(b)
      end
    end
  end
  return out
end

-- The math plugin of reveal.js that Quarto loads is written for MathJax 2, and with
-- `html-math-method: mathjax` it loads MathJax 3 or 4, which have no MathJax.Hub: the plugin stopped
-- on an error. MathJax typesets the page by itself, so this Hub ignores the settings and the
-- requests to typeset, and only runs the functions (the layout of the slides) after that.
-- Going back to MathJax 2 is not a way out: it would not know the shared macros.
local function mathjax_hub_for_slides()
  quarto.doc.include_text("in-header", [[
<script>
window.MathJax = { startup: { ready() {
  MathJax.startup.defaultReady();
  MathJax.Hub = {
    Config() {},
    Queue(f) { if (typeof f === "function") MathJax.startup.promise.then(() => f()); },
  };
} } };
</script>]])
end

return {
  slide_blocks = slide_blocks,
  mathjax_hub_for_slides = mathjax_hub_for_slides,
}
