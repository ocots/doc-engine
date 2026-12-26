-- The exercises, their answers and solutions, and what is only in a tutorial or an exam.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local bricks = require("ocots.bricks")

local is_latex, is_html, is_ipynb = state.is_latex, state.is_html, state.is_ipynb
local latex, latexb, wrap, concat = helpers.latex, helpers.latexb, helpers.wrap, helpers.concat
local inlines_to_latex, exercise_entry = helpers.inlines_to_latex, helpers.exercise_entry
local of_course = helpers.of_course
local details, render_statement, tabs = bricks.details, bricks.render_statement, bricks.tabs

-- An exercise holds its solution: ::: answer divs, after the question they answer (in the
-- item of the numbered list of questions) or at its top level. Each document places them:
--   inline (a tutorial, a practical work): each answer where it is, after its question;
--   after (the poly, the page of a chapter): the statement alone, then its solution,
--     the answers numbered as their questions.
-- The answers are shown only when this edition has the solution (the assembler leaves the
-- brick solution:exo:... out of the students' edition) and the view shows it.
-- An answer may have a short version (child divs variant="short" and "full"): the view
-- chooses, and the site gives both, in tabs. The tabs are in each answer, not around the
-- solution: an answer with a single version is then written once.
local function is_answer(b) return b.t == "Div" and b.classes:includes("answer") end

local function shows_answers(label)
  local s = "solution:" .. label
  local d = state.decisions[s]
  if not state.bricks[s] or not d or d.omit then return false end
  if state.td_numbers and state.td_numbers[label] then return state.td_solutions end
  return true
end

local function without_answers(blocks)
  return pandoc.Div(blocks):walk({ Div = function(d) if is_answer(d) then return {} end end }).content
end

-- The blocks of an answer, in the versions the view shows.
local function answer_blocks(label, div)
  local variants = {}
  for _, b in ipairs(div.content) do
    local v = b.t == "Div" and b.attributes["variant"]
    if v then variants[v] = b.content end
  end
  if not variants["full"] then return div.content end
  local shown = pandoc.List(state.decisions["solution:" .. label].variants)
  if #shown > 1 then return pandoc.List({ tabs(variants, shown, "solution") }) end
  return variants[shown[1]] or variants["full"]
end

-- The answers of an exercise, by place: before its questions, of question k, after them.
local function collect_answers(label, blocks)
  local intro, items, final = pandoc.List(), {}, pandoc.List()
  local seen_list = false
  for _, b in ipairs(blocks) do
    if is_answer(b) then
      (seen_list and final or intro):extend(answer_blocks(label, b))
    elseif b.t == "OrderedList" and not seen_list then
      seen_list = true
      local start = b.listAttributes and b.listAttributes.start or 1
      for k, item in ipairs(b.content) do
        for _, x in ipairs(item) do
          if is_answer(x) then
            local n = start + k - 1
            items[n] = items[n] or pandoc.List()
            items[n]:extend(answer_blocks(label, x))
          end
        end
      end
    end
  end
  return intro, items, final
end

-- The solution of an exercise, apart from it (mode "after"); nil without answers.
local function solution_after(label, blocks)
  local intro, items, final = collect_answers(label, blocks)
  local numbers = {}
  for n in pairs(items) do numbers[#numbers + 1] = n end
  table.sort(numbers)
  if #intro == 0 and #numbers == 0 and #final == 0 then return nil end
  local out = pandoc.List(intro)
  for _, n in ipairs(numbers) do
    if is_latex then
      out:insert(latexb(string.format("\\setcounter{question}{%d}", n - 1)))
      out:extend(wrap(latexb("\\begin{question}"), items[n], latexb("\\end{question}")))
    else
      out:insert(pandoc.OrderedList({ items[n] }, pandoc.ListAttributes(n)))
    end
  end
  out:extend(final)
  return out
end

-- "(2 points)", "(0,5 point)": the points of an exercise of an exam, or of an answer.
local function points_text(points)
  local n = tonumber(points)
  local word = (S.decimal == "," and n < 2 or n == 1) and S.point or S.points
  return "(" .. points:gsub("%.", S.decimal) .. "\u{a0}" .. word .. ")"
end

-- What an answer holds, its points first when it has some (an exam).
local function answer_content(label, div)
  local points = div.attributes["points"]
  local content = pandoc.List(answer_blocks(label, div))
  if not points then return content end
  local mark = pandoc.Emph({ pandoc.Str(points_text(points)) })
  if #content > 0 and content[1].t == "Para" then
    content[1] = pandoc.Para(concat({ mark, pandoc.Space() }, content[1].content))
  else
    content:insert(1, pandoc.Para({ mark }))
  end
  return content
end

-- An answer in place (mode "inline"), in the format of the document.
local function answer_inline(label, content)
  if is_latex then
    -- the first paragraph follows \\begin{correction} without a blank line, which would leave
    -- the mark of the template alone on its line
    local first = content[1]
    if first and (first.t == "Para" or first.t == "Plain") then
      content = pandoc.List(content)
      content[1] = pandoc.Para(concat({ latex("\\begin{correction}\n") }, first.content))
      content:insert(latexb("\\end{correction}"))
      return content
    end
    return wrap(latexb("\\begin{correction}"), content, latexb("\\end{correction}"))
  end
  if is_ipynb then  -- at the level of the cell: its code cells stay code cells
    return concat({ pandoc.Para({ pandoc.Strong(S.solution) }) }, content)
  end
  local d = state.decisions["solution:" .. label]
  return { pandoc.Div(details(S.solution, content, not d.fold, "ocots-proof ocots-solution"),
                      { class = "ocots-proof-wrap", ["data-solution-of"] = label }) }
end

-- The blocks of an exercise with its answers in place (or none), and, in a PDF, its first
-- numbered list as the questions of the template: \begin{question} ... \end{question},
-- then the correction of the question.
local function inline_answers(label, blocks, show)
  local out = pandoc.List()
  local listed = false
  for _, b in ipairs(blocks) do
    if is_answer(b) then
      if show then out:extend(answer_inline(label, answer_content(label, b))) end
    elseif b.t == "OrderedList" and not listed then
      listed = true
      local items = pandoc.List()
      for _, item in ipairs(b.content) do
        local question, answers = pandoc.List(), pandoc.List()
        for _, x in ipairs(item) do
          if is_answer(x) then
            if show then answers:extend(answer_inline(label, answer_content(label, x))) end
          else
            question:insert(x)
          end
        end
        if is_latex then
          out:extend(wrap(latexb("\\begin{question}"), question, latexb("\\end{question}")))
          out:extend(answers)
        else
          items:insert(concat(question, answers))
        end
      end
      if not is_latex then
        b.content = items
        out:insert(b)
      end
    else
      out:insert(b)
    end
  end
  return out
end

-- In a PDF, the first-level numbered lists of an exercise are its questions: the
-- environment question of the template, numbered by it.
local function questions(blocks)
  return inline_answers(nil, without_answers(blocks), false)
end

-- Tutorials and practical works give each answer after its question; the poly and the
-- pages of the chapters, after the exercise.
local function answers_inline_here()
  return state.td_numbers ~= nil or state.tp_document
end

local function render_exercise(label, title, body, points)
  local e, origin = exercise_entry(label)
  local show = shows_answers(label)
  if is_latex and state.in_poly then
    -- the poly: the label as a phantom label (the template labels the box itself), and the
    -- solution as its lower part, recorded for the end; without one, no reference to it
    local note = title and (", note={" .. inlines_to_latex(title) .. "}") or ""
    local solution = show and solution_after(label, body)
    local inner = questions(body)
    if solution then
      state.solutions_printed = true
      inner = concat(inner, { latexb("\\solution"), latexb("\\setcounter{question}{0}") }, solution)
    end
    return concat({ latexb(string.format("\\setcounter{ocots@exouter}{%d}\\setcounter{ocots@exinner}{%d}",
                                         e.value - 1, e.value - 1)) },
                  wrap(latexb("\\begin{exercise}[phantomlabel=" .. label .. (solution and "" or ", nosolution")
                              .. note .. "]"),
                       inner, latexb("\\end{exercise}")))
  end
  if is_latex then  -- a tutorial: the correction after each question
    local note = title and inlines_to_latex(title) or nil
    if origin then  -- where the exercise is in the poly
      note = (note and (note .. " --- ") or "") .. of_course(origin)
    end
    note = note and (", note={" .. note .. "}") or ""
    if points then note = note .. ", points=" .. points end
    return concat({ latexb(string.format("\\setcounter{ocots@exouter}{%d}\\setcounter{ocots@exinner}{%d}",
                                         e.value - 1, e.value - 1)) },
                  wrap(latexb("\\begin{exercise}[label=" .. label .. note .. "]"),
                       inline_answers(label, body, show), latexb("\\end{exercise}")))
  end
  if origin then
    local link = pandoc.Span({ pandoc.Str("("), pandoc.Link(of_course(origin), origin.page .. "#" .. label),
                               pandoc.Str(")") }, { class = "ocots-origin" })
    title = concat(title and concat(title, { pandoc.Space() }) or {}, { link })
  end
  if points then
    local mark = pandoc.Span({ pandoc.Str(points_text(points)) }, { class = "ocots-origin" })
    title = concat(title and concat(title, { pandoc.Space() }) or {}, { mark })
  end
  if answers_inline_here() then
    return render_statement(label, "exercise", title, inline_answers(label, body, show), false, nil, e)
  end
  local box = render_statement(label, "exercise", title, without_answers(body), false, nil, e)
  local solution = show and solution_after(label, body)
  if not solution then return box end
  local d = state.decisions["solution:" .. label]
  return { box, pandoc.Div(details(S.solution, solution, not d.fold, "ocots-proof ocots-solution"),
                           { class = "ocots-proof-wrap", ["data-solution-of"] = label }) }
end

-- The objectives and the "going further" of a tutorial: their word in bold, first.
local function lead_div(div, key)
  local content = div.content
  local lead = { pandoc.Strong(S[key] .. "."), pandoc.Space() }
  if #content > 0 and content[1].t == "Para" then
    content[1].content = concat(lead, content[1].content)
  else
    content:insert(1, pandoc.Para(lead))
  end
  if is_html then return pandoc.Div(content, { class = "ocots-" .. key }) end
  return content
end

-- The instructions of an exam. In a PDF, \maketitle writes them, with the note of this div; on the
-- site, a list, with the total of the points.
local function instructions(div)
  if is_latex then
    state.exam_note = #div.content > 0 and pandoc.MetaBlocks(div.content) or nil
    return {}
  end
  local items = pandoc.List()
  local function item(key, value)
    items:insert({ pandoc.Plain(concat({ pandoc.Strong(S[key] .. S.colon), pandoc.Space() }, value)) })
  end
  for _, key in ipairs({ "duration", "documents", "calculator" }) do
    item(key, { pandoc.Str(div.attributes[key]) })
  end
  if state.exam and state.exam.points > 0 then
    item("marks", { pandoc.Str(string.format("%d\u{a0}%s", state.exam.points, S.points)) })
  end
  return pandoc.Div(concat({ pandoc.BulletList(items) }, div.content), { class = "ocots-instructions" })
end

return {
  shows_answers = shows_answers,
  inline_answers = inline_answers,
  render_exercise = render_exercise,
  lead_div = lead_div,
  instructions = instructions,
}
