-- What a view shows of a div: the brick on the site, in a PDF or in a notebook, and the review
-- build.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local bricks = require("ocots.bricks")
local explorer = require("ocots.explorer")
local figures = require("ocots.figures")
local exercises = require("ocots.exercises")
local quiz = require("ocots.quiz")

local is_html, is_ipynb = state.is_html, state.is_ipynb
local html, concat = helpers.html, helpers.concat
local parts, brick_of, details = bricks.parts, bricks.brick_of, bricks.details
local render_statement, render_proof = bricks.render_statement, bricks.render_proof
local explorers, moved_to_explorer = explorer.explorers, explorer.moved_to_explorer
local copied, explorer_block = explorer.copied, explorer.explorer_block
local with_explorer, explorer_waits = explorer.with_explorer, explorer.explorer_waits
local render_figure = figures.render_figure
local shows_answers, inline_answers = exercises.shows_answers, exercises.inline_answers
local render_exercise, lead_div = exercises.render_exercise, exercises.lead_div
local instructions = exercises.instructions
local quiz_html, quiz_latex = quiz.quiz_html, quiz.quiz_latex

-- In a notebook, a brick is its title in bold and its content, at the top level: the
-- writer of pandoc makes code cells only of the cells of the top level.
local function render_notebook(label, kind, title, body)
  local e = state.entries[label]
  if kind == "exercise" then body = inline_answers(label, body, shows_answers(label)) end
  local head = pandoc.List()
  if kind == "solution" then
    head:insert(pandoc.Strong(S.solution))
  elseif e and e.name ~= "" then
    head:insert(pandoc.Strong(e.name .. " " .. e.number))
    if title then
      head:insert(pandoc.Space())
      head:insert(pandoc.Strong(concat({ pandoc.Str("(") }, title, { pandoc.Str(")") })))
    end
  end
  local out = pandoc.List()
  if #head > 0 then out:insert(pandoc.Para(head)) end
  out:extend(body)
  return out
end

-- What the site shows for a brick (nothing if the view omits it, unless `force`).
local function render_site(div, label, kind, force)
  local d = state.decisions[label]
  if d.omit and not force then return {} end
  if force and #d.variants == 0 then  -- omitted, or only in the appendix: show the first
    d = { variants = { state.bricks[label].variants[1] }, fold = d.fold }
  end
  if kind == "figure" then return render_figure(div, label, d.variants) end
  local title, variants, note = parts(div)
  if is_ipynb then return render_notebook(label, kind, title, variants[d.variants[1]]) end
  if kind == "proof" then
    local target = label:gsub("^proof:", "")
    local x = is_html and explorers[target]
    if not x then return render_proof(label, variants, d) end
    x.proof, x.proof_seen = div, true
    local proof = render_proof(label, variants, { variants = { d.variants[1] }, fold = d.fold })
    if not x.statement then return proof end
    return with_explorer({ proof }, explorer_block(target, x.statement.body, x.statement.note))
  end
  if kind == "exercise" then
    return render_exercise(label, title, variants[d.variants[1]], div.attributes["points"])
  end
  local body = variants[d.variants[1]]
  if kind == "prose" then
    if is_html and d.fold then return details(S.more, body, false) end
    return body
  end
  local copy = explorers[label] and copied(body)
  local box = render_statement(label, kind, title, body, is_html and d.fold, note)
  if copy and explorer_waits(label) then
    explorers[label].statement = { body = copy, note = note }
  elseif copy then
    return { box, with_explorer({}, explorer_block(label, copy, note)) }
  end
  return box
end

-- The review build: the brick as the site shows it, with a bar (label, number, choice of
-- each view) and, when it has several variants, all of them side by side, folded.
local function render_review(div, label, kind)
  local b = state.bricks[label]
  local e = state.entries[label]
  local d = state.decisions[label]
  local head = "<code>" .. label .. "</code>"
  if e and e.number ~= "" then head = head .. " · " .. e.name .. " " .. e.number end
  for _, v in ipairs(state.review.views) do
    head = head .. ' · <span class="ocots-rv-view">' .. v .. "</span> " .. state.review.bricks[label][v]
  end
  if b.lean then
    head = head .. ' · <span class="ocots-rv-view">lean</span> '
           .. S["lean-review"]:gsub("{n}", #b.lean.declarations)
           .. (b.lean.note and ", " .. S["lean-review-note"] or "")
  end
  local sol = state.review.bricks["solution:" .. label]
  if sol then  -- the answers of an exercise: its solution, a brick of its own
    head = head .. "<br><code>solution:" .. label .. "</code>"
    for _, v in ipairs(state.review.views) do
      head = head .. ' · <span class="ocots-rv-view">' .. v .. "</span> " .. sol[v]
    end
  end
  local out = pandoc.List({ html('<div class="ocots-rv-bar">' .. head .. "</div>") })
  local target = moved_to_explorer(label)
  local site
  if target then
    site = pandoc.Para({ pandoc.Emph((S["in-explorer"]:gsub("{(%w+)}",
      { explorer = S.explorer, statement = state.entries[target].name .. " " .. state.entries[target].number }))) })
  else
    site = render_site(div, label, kind, true)
  end
  if site.t then site = { site } end  -- one block, or a list of blocks
  if d.omit then
    out:insert(pandoc.Div(site, { class = "ocots-rv-omitted" }))
  else
    out:extend(site)
  end
  if kind ~= "figure" and #b.variants > 1 then
    local _, variants = parts(div)
    local cols = pandoc.List()
    for _, name in ipairs(b.variants) do
      cols:insert(pandoc.Div(concat({ html('<div class="ocots-rv-variant">' .. name .. "</div>") },
                                    variants[name]), { class = "ocots-rv-col" }))
    end
    out:extend(details(S["all-variants"] .. " (" .. #b.variants .. ")",
                       { pandoc.Div(cols, { class = "ocots-rv-grid" }) }, false, "ocots-rv-all"))
  end
  return pandoc.Div(out, { class = "ocots-rv" })
end

-- The review build: what the author must know about this page, at its top.
local function review_block(numbering)
  local blocks = pandoc.List()
  for _, f in ipairs(numbering.files) do
    if f.page == state.recorded_page and f.status == "draft" then
      blocks:insert(pandoc.Para({ pandoc.Strong(S.draft), pandoc.Space(),
        pandoc.Str(S["draft-text"]) }))
    end
  end
  local items = pandoc.List()
  for _, w in ipairs(state.review.warnings) do
    local page = w.page ~= pandoc.json.null and w.page or "index.html"
    if page == state.recorded_page then items:insert({ pandoc.Plain(w.text) }) end
  end
  if #items > 0 then
    blocks:insert(pandoc.Para(S.warnings))
    blocks:insert(pandoc.BulletList(items))
  end
  if #blocks == 0 then return nil end
  return pandoc.Div(blocks, { class = "ocots-rv-page" })
end

local function Div(div)
  -- Jupyter gives each executed cell another random id at every run, and nothing points to it
  if div.classes:includes("cell") and div.identifier:match("^" .. ("%x"):rep(8) .. "$") then
    div.identifier = ""
    return div
  end
  if div.classes:includes("quiz") then
    if is_html then return quiz_html(div) end
    return quiz_latex(div)
  end
  if div.classes:includes("instructions") then return instructions(div) end
  for _, key in ipairs({ "objectives", "further" }) do
    if div.classes:includes(key) then return lead_div(div, key) end
  end
  local label, kind = brick_of(div)
  -- A solution the assembler left out (the students' edition) is never rendered, here
  -- or anywhere: the safety of the edition does not depend on the views.
  if kind == "solution" and not state.bricks[label] then return {} end
  if not label then
    if div.identifier == "ocots-appendix" then return {} end
    return nil
  end
  if state.review then return render_review(div, label, kind) end
  if moved_to_explorer(label) then return {} end
  return render_site(div, label, kind, false)
end

return {
  review_block = review_block,
  Div = Div,
}
