-- The questions of a chapter (::: quiz), in each format.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")

local is_html = state.is_html
local latex, latexb, html = helpers.latex, helpers.latexb, helpers.html
local named_ref, concat, ref_text = helpers.named_ref, helpers.concat, helpers.ref_text
local ref_href, point_after, lead_words = helpers.ref_href, helpers.point_after, helpers.lead_words

local quiz_answers = pandoc.List()  -- the answers of the questions, in order (the poly)

-- A question taken apart: what is asked, its choices ({ text, why, right }), its answer.
local function quiz_parts(div)
  local ticks = { ["☐"] = false, ["☒"] = true }
  local asked, choices, answer = pandoc.List(), nil, pandoc.List()
  local function choice(item)
    local first = item[1] and (item[1].t == "Plain" or item[1].t == "Para") and item[1].content
    local right = first and first[1] and first[1].t == "Str" and ticks[first[1].text]
    if right == nil or not first then return nil end
    return { right = right, text = pandoc.List({ table.unpack(first, 3) }),
             why = pandoc.List({ table.unpack(item, 2) }) }
  end
  for _, b in ipairs(div.content) do
    local found = b.t == "BulletList" and not choices and b.content:map(choice)
    if b.t == "Div" and b.classes:includes("answer") then
      answer:extend(b.content)
    elseif found and #found == #b.content and #found > 0 then
      choices = found
    else
      asked:insert(b)
    end
  end
  return asked, pandoc.List(choices or {}), answer
end

local function several(choices)
  return #choices:filter(function(c) return c.right end) > 1
end

-- What to read again, after the answer.
local function quiz_about(div)
  local label = div.attributes["about"]
  local e = label and state.entries[label]
  if not e then return nil end
  local target = is_html and pandoc.Link(ref_text(e), ref_href(label, e), "", { class = "ocots-ref" })
    or latex(named_ref(e.name, label))
  return pandoc.Para({ pandoc.Str(S["quiz-again"]), pandoc.Space(), target, pandoc.Str(".") })
end

local function quiz_html(div)
  local asked, choices, answer = quiz_parts(div)
  local many = several(choices)
  local out = lead_words(point_after(S.quiz), asked)
  if many then out:insert(pandoc.Para({ pandoc.Emph(S["quiz-several"]) })) end
  local list = pandoc.List()
  for _, c in ipairs(choices) do
    -- off until the script of the style takes the question over
    local button = pandoc.List({ pandoc.RawInline("html", '<button type="button" disabled>') })
    button:extend(c.text)
    button:insert(pandoc.RawInline("html", "</button>"))
    local item = pandoc.List({ pandoc.Plain(button) })
    if #c.why > 0 then item:insert(pandoc.Div(c.why, { class = "ocots-quiz-why", hidden = "" })) end
    list:insert(pandoc.Div(item, { class = "ocots-quiz-choice", ["data-right"] = tostring(c.right) }))
  end
  out:insert(pandoc.Div(list, { class = "ocots-quiz-choices" }))
  local about = quiz_about(div)
  if about then answer:insert(about) end
  local open = state.review ~= nil
  out:insert(html('<details class="ocots-quiz-answer"' .. (open and " open" or "") .. "><summary>"
                  .. S["quiz-show"] .. "</summary>"))
  out:extend(answer)
  out:insert(html("</details>"))
  -- a list of pairs: the order of a table with keys changes from one run to the next
  return pandoc.Div(out, pandoc.Attr("", { "ocots-quiz" }, {
    { "data-several", tostring(many) }, { "data-check", S["quiz-check"] },
    { "data-text-right", S["quiz-right"] },
    { "data-text-wrong", S[many and "quiz-partly" or "quiz-wrong"] } }))
end

-- In the poly: the question with a number and the page of its answer, which comes at the
-- end with its choices again, the right ones ticked, and what explains each.
local function quiz_latex(div)
  local asked, choices, answer = quiz_parts(div)
  local n = #quiz_answers + 1
  local name = S.quiz .. " " .. n
  local function mark(what) return latex("\\phantomsection\\label{ocots-" .. what .. "-" .. n .. "}") end
  local function page(what)
    local target = "ocots-" .. what .. "-" .. n
    return latex("\\hyperref[" .. target .. "]{" .. S["quiz-page"] .. "~\\pageref*{" .. target .. "}}")
  end
  local out = lead_words({ mark("quiz"), pandoc.Str(point_after(name)) }, asked)
  if several(choices) then out:insert(pandoc.Para({ pandoc.Emph(S["quiz-several"]) })) end
  out:insert(pandoc.BulletList(choices:map(function(c)
    return { pandoc.Plain(concat({ pandoc.Str("☐"), pandoc.Space() }, c.text)) }
  end)))
  out:insert(pandoc.Para({ latex("\\hspace*{\\fill}{\\small "), pandoc.Str(S.answer:gsub("%s*:$", "")),
                           pandoc.Space(), page("answer"), latex(".}") }))
  local text = lead_words({ mark("answer"), pandoc.Str(name .. ","), pandoc.Space(), page("quiz"),
                            pandoc.Str(".") }, answer)
  text:insert(pandoc.BulletList(choices:map(function(c)
    local tick = pandoc.List({ pandoc.Str(c.right and "☒" or "☐"), pandoc.Space() })
    tick:extend(c.text)
    return concat({ pandoc.Plain(tick) }, c.why)
  end)))
  local about = quiz_about(div)
  if about then text:insert(about) end
  text:insert(latexb("\\bigskip"))
  quiz_answers:insert(text)
  return concat({ latexb("\\medskip") }, out, { latexb("\\medskip") })
end

-- On the slides, a quick question: its choices without their ticks, which would give the
-- answer, nor what explains them.
local function quiz_flash(div)
  local asked, choices, answer = quiz_parts(div)
  asked:insert(pandoc.BulletList(choices:map(function(c) return { pandoc.Plain(c.text) } end)))
  asked:insert(pandoc.Div(answer, { class = "answer" }))
  return pandoc.Div(asked, { class = "flash" })
end

-- The answers of the poly, after the solutions of the exercises.
local function quiz_answers_blocks()
  if #quiz_answers == 0 then return {} end
  local words = S["quiz-answers"]
  local level = state.poly_chapters and "chapter" or "section"
  local out = pandoc.List({ latexb("\\" .. level .. "*{" .. words .. "}\\addcontentsline{toc}{" .. level
    .. "}{" .. words .. "}" .. (state.poly_chapters and ("\\adjustmtc\\markboth{" .. words .. "}{" .. words .. "}") or "")) })
  for _, a in ipairs(quiz_answers) do out:extend(a) end
  return out
end

return {
  quiz_html = quiz_html,
  quiz_latex = quiz_latex,
  quiz_flash = quiz_flash,
  quiz_answers_blocks = quiz_answers_blocks,
}
