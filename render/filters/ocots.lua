--[[
Rendering filter for the bricks. It computes nothing: the numbering and the
decisions of each view come from the assembler (tools/assembler), in the
directory given by the metadata `ocots-assembly`; the view of the page is the
metadata `ocots-view` (article, site or slides). The review build of the site (profile
"review", metadata `ocots-review`) shows the site with, around every brick, what the
author needs: label, number, the choice of each view, all the variants, the omitted
bricks, the draft sections and the warnings of the page.

  numbering.json     entries (label -> kind, name, number, counter, value, page),
                     bricks (label -> kind, variants, target, figure, lean) and the
                     Lean setting (toolchain, Mathlib, admitted axioms)
  view-<name>.json   decisions (label -> variants, fold, appendix, omit) and what a PDF shows
                     of Lean (lean)
  review.json        what every view does with every brick, and the warnings (review build)

In LaTeX, the numbers are imposed: each numbered object is preceded by
\setcounter, so that LaTeX prints the number computed by the assembler (a
linter compares the .aux file with numbering.json).

The slides (view "slides", reveal.js) have one slide per brick shown, titled by its
subsection, and a title slide per part and section; the text outside the bricks is left
out. A reference leads to the slide of its target, or to the site when the slides omit it;
each slide links to its brick on the site; the site keeps its chapter-level links
to the slides.
A chapter with slides of its own (tools/assembler/assembler/slides.py) gives them instead:
their text, the bricks they include with their number, and their recurring elements
(opening, outline, invite, flash question, idea of a proof, bonus, "What you should be
able to do"); an answer comes after a pause (a fragment).

A statement linked to Lean (its declarations were checked by the build) gets a badge and,
on the site, a block "Explorer" with its declarations, the lean-note of the brick, its proof
and its models (examples with of="..."); in the PDF, what its view says (lean): nothing, a mark in its title, or this mark and an entry of
the appendix "Formalisation in Lean".

An activity placed in a chapter (::: {activity="name"}, assembler/activities.py) is its
sentence and its card on the site, a footnote in a PDF, and a note on the first slide of the
statement it is about.

A question of a chapter (::: quiz, assembler/quiz.py) is answered on the site (its buttons
are at work once assets/quiz.html of the style is loaded; without it, its answer unfolds); in
the poly, its answer is printed after the solutions; on the slides it is a quick question.
]]

local is_latex = quarto.doc.is_format("latex")
local is_html = quarto.doc.is_format("html")
-- the notebook of a practical work: its cells must stay at the top level
local is_ipynb = quarto.doc.is_format("ipynb")

local entries, bricks = {}, {}
local decisions = {}
local slide_decisions = nil  -- view-slides.json, for the cross-references of the slides
local review = nil          -- review.json, in the review build of the site
local view = ""
local current_page = ""
-- The same page as numbering.json names it: a practical work has one page per programming
-- language, and its objects are recorded on the page of the first one.
local recorded_page = ""
local appendix = pandoc.List()  -- proofs sent to the appendix (LaTeX)
local lean_appendix = pandoc.List()  -- statements linked to Lean, in order (LaTeX)
local lean_setting = nil
-- The words of the renderings, in the language of the work (numbering.json, "lang",
-- written by the assembler from tools/assembler/assembler/lang.py); English by default.
local S = {
  proof = "Proof", short = "Short", full = "Complete", static = "Static",
  interactive = "Interactive",
  ["no-data"] = "No experiment and no data: the figure draws formulas.",
  ["making-of"] = "Behind the scenes", experiment = "Experiment", ["data-title"] = "Data",
  row = "{n} row", rows = "{n} rows", drawing = "Drawing", ["drawing-interactive"] = "Interactive (Observable JS)",
  ["drawing-printed"] = "Printed (pgfplots)", more = "More",
  omitted = "not shown in this view", expand = "Expand all", collapse = "Collapse all",
  ["on-site"] = "This on the site", draft = "Draft:",
  ["draft-text"] = "not in the public edition.", warnings = "Warnings from the assembler:",
  ["all-variants"] = "All variants", references = "References", proofs = "Proofs",
  ["proof-of"] = "Proof of", ["proof-in-appendix"] = "The complete proof is in",
  quiz = "Question", ["quiz-several"] = "Several answers are right.", ["quiz-check"] = "Check",
  ["quiz-show"] = "Show the answer", ["quiz-again"] = "To read again:",
  ["quiz-right"] = "That is right.", ["quiz-wrong"] = "Not that one. Try again, or show the answer.",
  ["quiz-partly"] = "Not yet: the choices ticked are not exactly the right ones.",
  ["quiz-answers"] = "Answers to the questions", ["quiz-page"] = "page",
  appendix = "Appendix", outline = "Outline", skills = "What you should be able to do",
  idea = "Idea of the proof", flash = "Quick question", bonus = "Bonus", answer = "Answer:",
  ["proof-in-poly"] = "See the lecture notes.", ["special-case"] = "special case of",
}
local part_name = "Part"
local doc_files = nil  -- the content files of this PDF (metadata ocots-files): set of names
-- In a tutorial (its PDFs, its page): the exercises it includes from the course, with their
-- number in the tutorial (numbering.json, the file of the tutorial: "exercises"), and the
-- files of the course, to which its references say "of the lecture notes".
local td_numbers = nil
local td_solutions = false  -- does this edition give the solutions of the tutorial?
local exam = nil            -- an exam (its page, its PDFs): its file in numbering.json
local exam_note = nil       -- the note of its instructions, for the head of its PDF
local tp_document = false   -- a practical work (its page, its notebooks)
-- The poly (a PDF that is not a tutorial): the solution of an exercise goes into its box,
-- after \solution, and the template (solutions=end) prints them all at the end.
local in_poly = false        -- the poly (LaTeX): the solutions at the end
local poly_chapters = false  -- the poly is divided in chapters: a table of contents under each
local solutions_printed = false
local course_files = {}
local activities = pandoc.List()  -- numbering.json: the activities of this language
local index_used = false     -- at least one .idx/.idxdef entry in the poly
local citations = {}         -- key of a reference -> its number in the course
local references = nil       -- the blocks of the bibliography (references.json)

---------------------------------------------------------------- helpers

local function latex(s) return pandoc.RawInline("latex", s) end
local function latexb(s) return pandoc.RawBlock("latex", s) end
local function html(s) return pandoc.RawBlock("html", s) end

-- open .. items .. close, without table.unpack in the middle of a list
-- (there, Lua would only expand its first element).
local function wrap(open, items, close)
  local out = pandoc.List({ open })
  out:extend(items)
  out:insert(close)
  return out
end

-- A reference in LaTeX: the name and the number are one link, as on the site.
local function named_ref(name, label)
  return "\\hyperref[" .. label .. "]{" .. name .. "~\\ref*{" .. label .. "}}"
end


local function concat(...)
  local out = pandoc.List()
  for _, l in ipairs({ ... }) do out:extend(l) end
  return out
end

local function inlines_to_latex(inl)
  return pandoc.write(pandoc.Pandoc({ pandoc.Plain(inl) }), "latex"):gsub("\n$", "")
end

local function read_json(path)
  local f = io.open(path, "r")
  if not f then error("ocots.lua: run tools/assembler/assemble.py first (missing " .. path .. ")") end
  local data = pandoc.json.decode(f:read("a"), false)
  f:close()
  return data
end

-- \setcounter so that the next \refstepcounter gives the assembler's number.
local function impose(entry)
  local set = string.format("\\setcounter{%s}{%d}", entry.counter, entry.value - 1)
  if view == "slides" and entry.number then
    -- the slides in PDF (beamer): the number of the poly, chapter and section included
    -- (1.2.3: chapter 1, section 2), since the slides have neither of them
    local parts = {}
    for n in entry.number:gmatch("[^.]+") do parts[#parts + 1] = n end
    if #parts == 3 then
      set = string.format("\\setcounter{chapter}{%s}\\setcounter{section}{%s}", parts[1], parts[2]) .. set
    elseif #parts == 2 then
      set = string.format("\\setcounter{chapter}{%s}", parts[1]) .. set
    end
  end
  return latexb(set)
end

local function ref_text(r)
  if r.kind == "equation" then return "(" .. r.number .. ")" end
  return r.name .. " " .. r.number
end

local function slide_id(label) return "slide-" .. label:gsub(":", "-") end

-- Is this brick on a slide?
local function on_slide(label)
  local d = slide_decisions and slide_decisions[label]
  return d ~= nil and not d.omit
end

local function ref_href(label, r)
  if view == "slides" then
    -- pandoc writes an internal link of reveal.js #/id: the id alone here
    if bricks[label] and on_slide(label) then return "#" .. slide_id(label) end
    return r.page .. "#" .. label  -- the site
  end
  if r.page == recorded_page then return "#" .. label end
  return r.page .. "#" .. label
end

-- The entry of an exercise in this document: in a tutorial, its number there, and the
-- entry of the course (its origin); elsewhere, the entry of the course.
local function exercise_entry(label)
  local e = entries[label]
  local n = td_numbers and td_numbers[label]
  if not n then return e, nil end
  return { name = e.name, number = string.format("%d", n), value = n, counter = e.counter,
           page = e.page, file = e.file }, e
end

local function of_course(r)
  return (r.kind == "equation" and ("(" .. r.number .. ")") or ref_text(r)) .. " " .. S["of-course"]
end

local function omitted(label)
  local d = decisions[label]
  return d ~= nil and d.omit
end

---------------------------------------------------------------- inlines

-- A bibliographic citation: [@abbott2015, chap. 2] -> "[1, chap. 2]". The number is that of
-- the whole course (numbering.json, citations): a link to the bibliography, except in a
-- document that has none (a tutorial, the slides, a notebook).
local function citation(cite)
  local between = ","  -- [1, 2], and [1, chap. 2; 2]
  for _, c in ipairs(cite.citations) do
    if #c.prefix + #c.suffix > 0 then between = ";" end
  end
  local out = pandoc.List({ pandoc.Str("[") })
  for i, c in ipairs(cite.citations) do
    if i > 1 then out:extend({ pandoc.Str(between), pandoc.Space() }) end
    if #c.prefix > 0 then
      out:extend(c.prefix)
      out:insert(pandoc.Space())
    end
    local n = string.format("%d", citations[c.id])
    if in_poly then
      out:insert(latex("\\citeproc{ref-" .. c.id .. "}{" .. n .. "}"))
    elseif is_html then
      out:insert(pandoc.Link(n, (current_page == "bibliographie.html" and "" or "bibliographie.html")
                             .. "#ref-" .. c.id, "", { class = "ocots-ref" }))
    else
      out:insert(pandoc.Str(n))
    end
    out:extend(c.suffix)
  end
  out:insert(pandoc.Str("]"))
  if td_numbers and not is_html then
    out:extend({ pandoc.Space(), pandoc.Str(S["of-course"]) })
  end
  return out
end

-- Cross-references: @thm:adjoint (pandoc Cite) -> "Theorem 1.4", link or \ref.
local function Cite(cite)
  local bibliographic = 0
  for _, c in ipairs(cite.citations) do
    if citations[c.id] then
      bibliographic = bibliographic + 1
    elseif not entries[c.id] then
      return nil
    end
  end
  if bibliographic > 0 then
    if bibliographic < #cite.citations then
      error("a reference and a cross-reference in the same brackets: " .. pandoc.utils.stringify(cite))
    end
    return citation(cite)
  end
  local out = pandoc.List()
  for i, c in ipairs(cite.citations) do
    local r = entries[c.id]
    if i > 1 then out:insert(pandoc.Str(", ")) end
    local n = td_numbers and td_numbers[c.id]
    if n then
      -- an exercise this tutorial includes: its number here
      if is_latex then
        out:insert(latex(named_ref(r.name, c.id)))
      else
        out:insert(pandoc.Link(r.name .. " " .. string.format("%d", n), "#" .. c.id, "",
                               { class = "ocots-ref" }))
      end
    elseif td_numbers and course_files[r.file] then
      -- from a tutorial, the course: "Exercice 1.4.2 du poly", a link on the site
      if is_html then
        out:insert(pandoc.Link(of_course(r), r.page .. "#" .. c.id, "", { class = "ocots-ref" }))
      else
        out:insert(pandoc.Str(of_course(r)))
      end
    elseif (is_latex or is_ipynb) and doc_files and not doc_files[r.file] then
      -- another document (the poly, from a tutorial): its number, without a link
      out:insert(pandoc.Str(r.kind == "equation" and ("(" .. r.number .. ")") or ref_text(r)))
    elseif is_latex then
      if r.kind == "equation" then
        out:insert(latex("\\eqref{" .. c.id .. "}"))
      else
        out:insert(latex(named_ref(r.name, c.id)))
      end
    elseif omitted(c.id) and view ~= "slides" then
      out:insert(pandoc.Span(ref_text(r), { class = "ocots-ref-omitted",
                                            title = S.omitted }))
    else
      out:insert(pandoc.Link(ref_text(r), ref_href(c.id, r), "", { class = "ocots-ref" }))
    end
  end
  return out
end

-- Index: [text]{.idxdef entry="..."} and [text]{.idx}. The entry is explicit when the
-- sort key or a subentry is needed ("Cout@Coût!de Bolza"); otherwise the text is the key.
local function escape_index_entry(s)
  return (s:gsub("[!@|\"]", function(c) return '"' .. c end))
end

local function Span(span)
  local def = span.classes:includes("idxdef")
  if not def and not span.classes:includes("idx") then
    if span.classes:includes("hyp") then return span.content end  -- a name, for the assembler
    return nil
  end
  if is_latex then
    if not in_poly then return span.content end  -- a tutorial or the slides: no index
    local entry = span.attributes["entry"] or escape_index_entry(pandoc.utils.stringify(span.content))
    index_used = true
    local out = pandoc.List({ latex("\\index{" .. entry .. (def and "|textbf" or "") .. "}") })
    out:extend(span.content)
    return out
  end
  if not def and span.identifier == "" then return span.content end
  return pandoc.Span(span.content, { id = span.identifier, class = def and "ocots-def" or nil })
end

-- The anchors of the index on the site: idx-<n>, n the rank of the mark on the page, as the
-- assembler counts them (resources.py): in the order of the text, before the page changes.
local function index_anchors(doc)
  local n = 0
  return doc:walk({
    traverse = "topdown",
    Span = function(span)
      if span.classes:includes("idxdef") or span.classes:includes("idx") then
        n = n + 1
        if span.identifier == "" then span.identifier = "idx-" .. n end
        return span
      end
    end,
  })
end

-- The shared macros (content/macros.tex), expanded in the notebooks: the KaTeX of VS Code
-- and of JupyterLab renders each cell alone, and a cell of \newcommand does not reach the
-- others. A notebook has thus no macro of its own: \abs{x} is written out.
local notebook_macros = nil  -- name -> { n = number of arguments, body = text }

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
      local m = notebook_macros[name]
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

-- Equations: $$ \label{eq:x} ... $$ -> equation environment, or \tag in HTML.
local function Math(m)
  if notebook_macros then m.text = expand_macros(m.text) end
  if m.mathtype ~= "DisplayMath" then return notebook_macros and m or nil end
  local label = m.text:match("\\label{(eq:[^}]+)}")
  if not label then return notebook_macros and m or nil end
  local r = entries[label]
  if is_latex then
    local body = m.text:gsub("\\label{eq:[^}]+}", ""):gsub("\n%s*\n", "\n")
                       :gsub("^%s+", ""):gsub("%s+$", "")
    return latex(string.format("\\setcounter{equation}{%d}", r.value - 1) .. "\\begin{equation}\\label{"
                 .. label .. "}" .. body .. "\\end{equation}")
  end
  local text = m.text:gsub("\\label{eq:[^}]+}", "\\tag{" .. r.number .. "}")
  return pandoc.Span({ pandoc.Math("DisplayMath", text) }, { id = label, class = "ocots-equation" })
end

---------------------------------------------------------------- bricks

-- Title (inlines or nil), variants (name -> blocks) and lean-note (blocks or nil) of a
-- brick. The lean-note may stand next to content that is not in variant divs ("full").
local function parts(div)
  local content = div.content
  local title = nil
  if #content > 0 and content[1].t == "Header" then
    title = content[1].content
    content = pandoc.List({ table.unpack(content, 2) })
  end
  local variants, note = {}, nil
  local found = false
  local plain = pandoc.List()
  for _, b in ipairs(content) do
    local v = b.t == "Div" and b.attributes["variant"]
    if v == "lean-note" then
      note = b.content
    elseif v then
      variants[v] = b.content
      found = true
    else
      plain:insert(b)
    end
  end
  if not found then variants["full"] = plain end
  return title, variants, note
end

local function brick_of(div)
  local target = div.attributes["proof-of"]
  if target then return "proof:" .. target, "proof" end
  local b = bricks[div.identifier]
  if b then return div.identifier, b.kind end
  return nil, nil
end

local function details(summary_html, blocks, open, class)
  return wrap(html('<details class="ocots-fold ' .. (class or "") .. '"' .. (open and " open" or "")
                   .. '><summary>' .. summary_html .. '</summary>'),
              blocks, html("</details>"))
end

local function box_title_html(name, title)
  local t = "<strong>" .. name .. "</strong>"
  if title then
    t = t .. " " .. pandoc.write(pandoc.Pandoc({ pandoc.Plain(title) }), "html"):gsub("\n$", "")
  end
  return t
end

-- The name of an unnumbered box or of a proof, as the template composes it: a full stop
-- after it, unless it already ends with strong punctuation.
local function point_after(name)
  return name .. (name:match("[%.%!%?:]$") and "" or ".")
end

---------------------------------------------------------------- Lean

-- What the PDF shows of them (its view: lean = "none" | "mark" | "appendix").
local lean_print = "none"

local function lean_version() return (lean_setting.toolchain:gsub("^.*:", "")) end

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
  if view ~= "site" then return "<span " .. attrs .. ">" .. text .. "</span>" end
  return "<a " .. attrs .. ' href="#' .. explorer_id(bricks[label].of or label)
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
    { axioms = code_list(lean_setting.axioms), lean = lean_version(), mathlib = lean_setting.mathlib })) },
    { class = "ocots-code-data" }))
  return out
end

-- A proof or an example that ends with a paragraph: \qedhere at its end, or its end symbol would
-- stand alone on the line below (the template's rule, checked by ocots-lint); in a displayed
-- equation, \qedhere goes into the equation.
local function qed_here(body)
  local last = body[#body]
  if not last or (last.t ~= "Para" and last.t ~= "Plain") then return body end
  local inl = last.content
  local i = #inl
  while i > 0 and (inl[i].t == "Space" or inl[i].t == "SoftBreak") do i = i - 1 end
  if i > 0 and inl[i].t == "Math" and inl[i].mathtype == "DisplayMath" then
    inl[i] = pandoc.Math("DisplayMath", inl[i].text:gsub("%s*$", "") .. " \\qedhere")
  elseif i > 0 then
    while #inl > i do inl:remove(#inl) end
    inl:insert(pandoc.Space())
    inl:insert(latex("\\qedhere"))
  end
  return body
end

local function render_statement(label, kind, title, body, fold, note, entry)
  local e = entry or entries[label]
  local lean = bricks[label] and bricks[label].lean
  if is_latex then
    if lean then
      if lean_print == "appendix" then
        lean_appendix:insert({ label = label, lean = lean, note = note })
        title = concat(title or {}, { latex("\\ocotsleanmark{lean:" .. label .. "}") })
      elseif lean_print == "mark" then
        title = concat(title or {}, { latex("\\ocotsleansign{}") })
      end
    end
    local t = title and inlines_to_latex(title) or ""
    local open
    if e.counter == "theorem" then
      open = "\\begin{" .. kind .. "}{" .. t .. "}{" .. label .. "}"
    else
      open = "\\begin{" .. kind .. "}" .. (title and ("[" .. t .. "]") or "") .. "\\label{" .. label .. "}"
    end
    if kind == "example" then body = qed_here(pandoc.List(body)) end
    return concat({ impose(e) }, wrap(latexb(open), body, latexb("\\end{" .. kind .. "}")))
  end
  local name = e.name .. " " .. e.number
  -- the actions of the brick, on the right of its title
  local extra = lean and lean_badge_html(label, lean) or ""
  if extra ~= "" then extra = '<span class="ocots-box-actions">' .. extra .. "</span>" end
  if fold then
    local inner = pandoc.Div(body, { class = "ocots-box-body" })
    local summary = box_title_html(name, title) .. extra
    return pandoc.Div(details(summary, { inner }, false, "ocots-box-fold"),
                      { id = label, class = "ocots-box ocots-" .. kind })
  end
  local head = pandoc.List({ pandoc.Strong(name) })
  if title then
    head:insert(pandoc.Space())
    head:insert(pandoc.Span(title, { class = "ocots-box-name" }))
  end
  if extra ~= "" then
    head:insert(pandoc.RawInline("html", extra))
  end
  return pandoc.Div({ pandoc.Div({ pandoc.Plain(head) }, { class = "ocots-box-title" }),
                      pandoc.Div(body, { class = "ocots-box-body" }) },
                    { id = label, class = "ocots-box ocots-" .. kind })
end

local function variant_name(v) return S[v] or v end

-- Tabs. Tabs of the same group (proof, figure, code) are switched together on every page,
-- and the reader's choice is remembered (Quarto's tab groups): one choice, for instance, of
-- the short or the complete proofs.
local function tabs(variants, names, group)
  local content = pandoc.List()
  for _, v in ipairs(names) do
    content:insert(pandoc.Header(6, variant_name(v)))
    content:extend(variants[v])
  end
  return pandoc.Div(content, { class = "panel-tabset", group = group })
end

local function render_proof(label, variants, d)
  local target = label:gsub("^proof:", "")
  if is_latex then
    local out = pandoc.List()
    if #d.variants == 1 then
      local body = qed_here(pandoc.List(variants[d.variants[1]]))
      if d.appendix then
        body:insert(pandoc.Para({ pandoc.Str(S["proof-in-appendix"]), pandoc.Space(),
          latex(named_ref(S.appendix, "app:" .. label)), pandoc.Str(".") }))
      end
      out:extend(wrap(latexb("\\begin{proof}[" .. S.proof .. "]"), body, latexb("\\end{proof}")))
    end
    if d.appendix then
      appendix:insert({ label = label, target = target, blocks = variants[d.appendix] })
    end
    return out
  end
  local body
  if #d.variants > 1 then
    body = { tabs(variants, d.variants, "proof") }
  else
    body = variants[d.variants[1]]
  end
  return pandoc.Div(details(point_after(S.proof), body, not d.fold, "ocots-proof"), { class = "ocots-proof-wrap" })
end

---------------------------------------------------------------- the block "Explorer"

-- Under a statement that has Lean, a model or a counter-model, on the site: one block with the
-- statement, its proof, its models and its counter-models, each as a text and in Lean. The proof is
-- also in the text, as for any other statement: folded, in its first variant; the block comes
-- after it. An example of the text is in both places too; those of the collection are in the block
-- only. The HTML is a contract with design-tokens (tests/fixtures/explorer.html there), whose
-- script opens the block in a window, with a menu and tabs.
-- label of a statement -> { proof = its div, models = the divs of its models,
--                           statement = its text and its note, kept for the proof }
local explorers = {}

local function collect_explorers(blocks)
  local function of(target)
    explorers[target] = explorers[target] or { models = pandoc.List() }
    return explorers[target]
  end
  for _, b in ipairs(blocks) do
    local label = b.t == "Div" and brick_of(b)
    local brick = label and bricks[label]
    if brick and brick.of then
      of(brick.of).models:insert(b)
    elseif brick and brick.lean then
      of(label)
    end
  end
  for _, b in ipairs(blocks) do
    local target = b.t == "Div" and b.attributes["proof-of"]
    if target and explorers[target] then explorers[target].proof = b end
  end
end

-- The statement whose block holds this brick, which is then not in the text; or nil.
local function moved_to_explorer(label)
  local target = bricks[label].place == "collection" and bricks[label].of or nil
  return target and explorers[target] and target or nil
end

-- A copy of what is also in the page: without its anchors nor its notes, which would be twice.
local function copied(blocks)
  local function bare(x) x.identifier = ""; return x end
  return pandoc.Div(blocks):walk({ Div = bare, Span = bare, Header = bare, Link = bare, Image = bare,
                                   Code = bare, CodeBlock = bare, Table = bare,
                                   Note = function() return {} end }).content
end

local function inlines_html(inl)
  return (pandoc.write(pandoc.Pandoc({ pandoc.Plain(inl) }), "html"):gsub("\n$", ""))
end

-- An entry: its name (HTML), its text and its Lean (blocks or nil); `attrs`, a list of pairs.
local function explorer_item(id, attrs, name, text, lean)
  local out = pandoc.List({ html('<p class="ocots-explorer-name">' .. name .. "</p>") })
  if text then out:insert(pandoc.Div(text, { class = "ocots-explorer-text" })) end
  if lean then out:insert(pandoc.Div(lean, { class = "ocots-explorer-lean" })) end
  return pandoc.Div(out, pandoc.Attr(id, { "ocots-explorer-item" }, attrs))
end

local function explorer_proof(target, div, lean)
  local out = pandoc.List()
  local label = "proof:" .. target
  local d = div and decisions[label]
  local lean_proof = lean and lean_pane(lean, nil, "proof")
  if not d or d.omit then
    if lean_proof then
      out:insert(explorer_item("", { { "data-item", label } }, S.proof, nil, lean_proof))
    end
    return out
  end
  local _, variants = parts(div)
  for i, v in ipairs(d.variants) do
    local attrs, name = { { "data-item", label } }, S.proof
    if #d.variants > 1 then
      attrs = { { "data-item", label }, { "data-group", S.proof }, { "data-menu", variant_name(v) } }
      name = name .. " (" .. pandoc.text.lower(variant_name(v)) .. ")"
    end
    -- the first variant is also in the text; the proof in Lean is a complete one: with the last
    out:insert(explorer_item("", attrs, name, i == 1 and copied(variants[v]) or variants[v],
                             i == #d.variants and lean_proof or nil))
  end
  return out
end

local function explorer_models(target, divs)
  local hypotheses = bricks[target].hypotheses or {}
  local models, counters, per_hypothesis = pandoc.List(), pandoc.List(), {}
  for _, div in ipairs(divs) do
    local drops = bricks[div.identifier].drops
    if drops then per_hypothesis[drops] = (per_hypothesis[drops] or 0) + 1 end
  end
  for _, div in ipairs(divs) do
    local label = div.identifier
    local b, d = bricks[label], decisions[label]
    if not d.omit then
      local title, variants, note = parts(div)
      local body = variants[d.variants[1]]
      local collected = b.place == "collection"
      local e = entries[label]
      local list = b.drops and counters or models
      local role, menu = S.model, b.title ~= "" and b.title or (S.model .. " " .. (#list + 1))
      if b.drops then
        local fields = { hypothesis = hypotheses[b.drops] }
        role = S["counter-model"]:gsub("{(%w+)}", fields)
        menu = S.without:gsub("{(%w+)}", fields)
        if per_hypothesis[b.drops] > 1 and b.title ~= "" then menu = menu .. " : " .. b.title end
      end
      local name = pandoc.List({ pandoc.Str(role) })
      if not collected then  -- it is in the text: its number, a link to it
        name:extend({ pandoc.Str(" ("), pandoc.Link(ref_text(e), "#" .. label), pandoc.Str(")") })
      end
      if title then name = concat(name, { pandoc.Str(". ") }, title) end
      list:insert(explorer_item(collected and label or "",
        { { "data-item", label }, { "data-group", S[b.drops and "counter-models" or "models"] },
          { "data-menu", menu } },
        inlines_html(collected and name or copied({ pandoc.Plain(name) })[1].content),
        collected and body or copied(body), b.lean and lean_pane(b.lean, note)))
    end
  end
  return concat(models, counters)
end

local function explorer_block(label, body, note)
  local x, lean = explorers[label], bricks[label].lean
  local items = pandoc.List({ explorer_item("", { { "data-item", label } }, S["explorer-statement"],
                                            body, lean and lean_pane(lean, note, "statement")) })
  items:extend(explorer_proof(label, x.proof, lean))
  items:extend(explorer_models(label, x.models))
  return pandoc.Div(wrap(html('<details class="ocots-fold ocots-explorer" id="' .. explorer_id(label)
                              .. '"><summary>' .. S.explorer .. "</summary>"),
                         { pandoc.Div(items, { class = "ocots-explorer-body" }) }, html("</details>")))
end

-- The proof of a statement (or nothing) and its block "Explorer", side by side for the style.
local function with_explorer(blocks, block)
  return pandoc.Div(concat(blocks, { block }), { class = "ocots-with-explorer" })
end

-- Whether the block of a statement waits for its proof, which comes later in the page.
local function explorer_waits(label)
  local d = explorers[label].proof and decisions["proof:" .. label]
  return d and not d.omit and not explorers[label].proof_seen
end

-- Figures. Everything comes from numbering.json (computed from the label by the assembler):
-- the pgfplots source, the data and the scripts that write them, and the interactive version.
local root = ".."              -- the repository, seen from render/
local interactive = {}         -- label -> blocks of the compiled Observable JS cells

local function read_file(path)
  local f = io.open(root .. "/" .. path, "r")
  if not f then error("ocots.lua: missing " .. path) end
  local text = f:read("a")
  f:close()
  return text
end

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
  local e = entries[label]
  local fig = bricks[label].figure
  local caption = div.content[1] and div.content[1].content or {}
  if is_latex then
    local name = fig.tex:match("([^/]+)%.tex$")
    -- on a slide, the figure at the height that leaves room for its caption
    local input = "\\input{figures/" .. name .. "}"
    if view == "slides" then input = "\\resizebox{!}{0.4\\textheight}{" .. input .. "}" end
    return { impose(e), latexb("\\begin{figure}[ht!]\n\\centering\n" .. input ..
      "\n\\caption{" .. inlines_to_latex(caption) .. "}\n\\label{" .. label .. "}\n\\end{figure}") }
  end
  local views = {}
  for _, v in ipairs(shown) do
    if v == "static" then
      local svg = "generated/" .. fig.tex:match("([^/]+)%.tex$") .. ".svg"
      -- on the site, a click opens the figure in the lightbox of Quarto (class lightbox),
      -- at the size of the screen (ocots-style, ocots-site.scss); not on a slide
      local classes = view == "slides" and "ocots-figure-img" or "ocots-figure-img lightbox"
      views[v] = { pandoc.Plain({ pandoc.Image({}, svg, "", { class = classes }) }) }
    else
      local blocks = interactive[label]
      if not blocks then error("ocots.lua: no interactive cells for " .. label) end
      interactive[label] = nil  -- the compiled cells can be shown only once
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
                     view == "slides" and {} or making_of(fig, shows_interactive))
  return pandoc.Div(out, { id = label, class = "ocots-figure" })
end

---------------------------------------------------------------- exercises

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
  local d = decisions[s]
  if not bricks[s] or not d or d.omit then return false end
  if td_numbers and td_numbers[label] then return td_solutions end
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
  local shown = pandoc.List(decisions["solution:" .. label].variants)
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
  local d = decisions["solution:" .. label]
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
  return td_numbers ~= nil or tp_document
end

local function render_exercise(label, title, body, points)
  local e, origin = exercise_entry(label)
  local show = shows_answers(label)
  if is_latex and in_poly then
    -- the poly: the label as a phantom label (the template labels the box itself), and the
    -- solution as its lower part, recorded for the end; without one, no reference to it
    local note = title and (", note={" .. inlines_to_latex(title) .. "}") or ""
    local solution = show and solution_after(label, body)
    local inner = questions(body)
    if solution then
      solutions_printed = true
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
  local d = decisions["solution:" .. label]
  return { box, pandoc.Div(details(S.solution, solution, not d.fold, "ocots-proof ocots-solution"),
                           { class = "ocots-proof-wrap", ["data-solution-of"] = label }) }
end

-- In a notebook, a brick is its title in bold and its content, at the top level: the
-- writer of pandoc makes code cells only of the cells of the top level.
local function render_notebook(label, kind, title, body)
  local e = entries[label]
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
  local d = decisions[label]
  if d.omit and not force then return {} end
  if force and #d.variants == 0 then  -- omitted, or only in the appendix: show the first
    d = { variants = { bricks[label].variants[1] }, fold = d.fold }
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
  local b = bricks[label]
  local e = entries[label]
  local d = decisions[label]
  local head = "<code>" .. label .. "</code>"
  if e and e.number ~= "" then head = head .. " · " .. e.name .. " " .. e.number end
  for _, v in ipairs(review.views) do
    head = head .. ' · <span class="ocots-rv-view">' .. v .. "</span> " .. review.bricks[label][v]
  end
  if b.lean then
    head = head .. ' · <span class="ocots-rv-view">lean</span> '
           .. S["lean-review"]:gsub("{n}", #b.lean.declarations)
           .. (b.lean.note and ", " .. S["lean-review-note"] or "")
  end
  local sol = review.bricks["solution:" .. label]
  if sol then  -- the answers of an exercise: its solution, a brick of its own
    head = head .. "<br><code>solution:" .. label .. "</code>"
    for _, v in ipairs(review.views) do
      head = head .. ' · <span class="ocots-rv-view">' .. v .. "</span> " .. sol[v]
    end
  end
  local out = pandoc.List({ html('<div class="ocots-rv-bar">' .. head .. "</div>") })
  local target = moved_to_explorer(label)
  local site
  if target then
    site = pandoc.Para({ pandoc.Emph((S["in-explorer"]:gsub("{(%w+)}",
      { explorer = S.explorer, statement = entries[target].name .. " " .. entries[target].number }))) })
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
    exam_note = #div.content > 0 and pandoc.MetaBlocks(div.content) or nil
    return {}
  end
  local items = pandoc.List()
  local function item(key, value)
    items:insert({ pandoc.Plain(concat({ pandoc.Strong(S[key] .. S.colon), pandoc.Space() }, value)) })
  end
  for _, key in ipairs({ "duration", "documents", "calculator" }) do
    item(key, { pandoc.Str(div.attributes[key]) })
  end
  if exam and exam.points > 0 then
    item("marks", { pandoc.Str(string.format("%d\u{a0}%s", exam.points, S.points)) })
  end
  return pandoc.Div(concat({ pandoc.BulletList(items) }, div.content), { class = "ocots-instructions" })
end

---------------------------------------------------------------- questions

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

local function lead_words(words, blocks)
  blocks = pandoc.List(blocks)
  local first = pandoc.List({ pandoc.Strong(words), pandoc.Space() })
  if #blocks > 0 and blocks[1].t == "Para" then
    blocks[1] = pandoc.Para(concat(first, blocks[1].content))
  else
    blocks:insert(1, pandoc.Para(first))
  end
  return blocks
end

-- What to read again, after the answer.
local function quiz_about(div)
  local label = div.attributes["about"]
  local e = label and entries[label]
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
  local open = review ~= nil
  out:insert(html('<details class="ocots-quiz-answer"' .. (open and " open" or "") .. "><summary>"
                  .. S["quiz-show"] .. "</summary>"))
  out:extend(answer)
  out:insert(html("</details>"))
  return pandoc.Div(out, { class = "ocots-quiz", ["data-several"] = tostring(many),
    ["data-check"] = S["quiz-check"], ["data-text-right"] = S["quiz-right"],
    ["data-text-wrong"] = S[many and "quiz-partly" or "quiz-wrong"] })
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
  local level = poly_chapters and "chapter" or "section"
  local out = pandoc.List({ latexb("\\" .. level .. "*{" .. words .. "}\\addcontentsline{toc}{" .. level
    .. "}{" .. words .. "}" .. (poly_chapters and ("\\adjustmtc\\markboth{" .. words .. "}{" .. words .. "}") or "")) })
  for _, a in ipairs(quiz_answers) do out:extend(a) end
  return out
end

local function Div(div)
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
  if kind == "solution" and not bricks[label] then return {} end
  if not label then
    if div.identifier == "ocots-appendix" then return {} end
    return nil
  end
  if review then return render_review(div, label, kind) end
  if moved_to_explorer(label) then return {} end
  return render_site(div, label, kind, false)
end

-- The title of a page of the site, in two steps as in the PDF: « Chapitre 1 », « TD 1 »,
-- « Partie 1 » in small above the title alone. The title is raw HTML, not a heading of
-- pandoc: a heading would hold the whole page in its section, and « On this page » would
-- start with it; it starts with the sections.
local function page_title(kicker, h, class)
  local inner = pandoc.write(pandoc.Pandoc({ pandoc.Plain(h.content) }), "html"):gsub("\n$", "")
  return { pandoc.Div({ pandoc.Plain({ pandoc.Str(kicker) }) }, { class = "ocots-kicker" }),
           html('<h1 id="' .. h.identifier .. '" class="ocots-page-title' .. (class or "") .. '">'
                .. inner .. "</h1>") }
end

local function Header(h)
  local r = entries[h.identifier]
  if not r then return nil end
  if r.kind == "td" or r.kind == "tp" or r.kind == "exam" then
    if is_latex or is_ipynb then return {} end  -- the title of the document says it
    if view == "site" then return page_title(r.name .. " " .. r.number, h) end
    h.content = concat({ pandoc.Str(r.name .. " " .. r.number .. ". ") }, h.content)
    h.classes:insert("unnumbered")
    return h
  end
  if is_latex and exam then  -- the parts of an exam, with their total of points
    return latexb("\\begin{docpart}\n" .. inlines_to_latex(h.content) .. "\n\\end{docpart}\\label{"
                  .. h.identifier .. "}")
  end
  if is_latex and (view == "td" or view == "td-corrige") then
    -- the sections of a tutorial: \\section of the class ocots-td
    return { impose(r), pandoc.Header(1, h.content, h.attr) }
  end
  if r.kind == "part" then
    if is_latex then
      return { impose(r), latexb("\\part{" .. inlines_to_latex(h.content) .. "}\\label{" .. h.identifier .. "}") }
    end
    if view == "site" then return page_title(part_name .. " " .. r.number, h, " ocots-part") end
    local content = concat({ pandoc.Str(part_name .. " " .. r.number .. ". ") }, h.content)
    return pandoc.Header(1, content, { id = h.identifier, class = "ocots-part unnumbered" })
  end
  if is_latex and poly_chapters and r.kind == "section" and h.level == 1 then
    return { impose(r), h, latexb("\\minitoc") }
  end
  if is_latex then return { impose(r), h } end
  if is_ipynb then
    h.content = concat({ pandoc.Str(r.number), pandoc.Space() }, h.content)
    h.classes:insert("unnumbered")
    return h
  end
  -- the title of the page of a chapter (or of a section, in an article): in two steps
  if view == "site" and h.level == 1 and not r.number:find(".", 1, true) then
    return page_title(r.name .. " " .. r.number, h)
  end
  h.content = concat({ pandoc.Span(r.number, { class = "ocots-secnum" }), pandoc.Space() }, h.content)
  h.classes:insert("unnumbered")
  return h
end

-- The selector of the programming languages of a practical work (their logos), written by the
-- assembler before the page, goes on the line of the title, on its right: the kicker and the
-- title on the left, the logos on the right (#47).
local function langs_beside_title(blocks)
  local langs, kicker, title
  for i, b in ipairs(blocks) do
    if b.t == "Div" and b.classes:includes("ocots-tp-langs") and not langs then langs = i end
    if b.t == "Div" and b.classes:includes("ocots-kicker") and not kicker then kicker = i end
    if b.t == "RawBlock" and b.text:find('class="ocots-page-title', 1, true) and not title then
      title = i
    end
  end
  if not (langs and kicker and title and kicker + 1 == title) then return end
  local selector = blocks[langs]
  local head = pandoc.Div({ blocks[kicker], blocks[title] }, { class = "ocots-title-text" })
  local row = pandoc.Div({ head, selector }, { class = "ocots-title-row" })
  -- from the last index to the first, so that the indices stay valid
  local drop = { langs, kicker, title }
  table.sort(drop, function(x, y) return x > y end)
  for _, i in ipairs(drop) do blocks:remove(i) end
  blocks:insert(math.min(langs, kicker), row)
end

-- The full title of each page of the course (« Chapitre 1 · Suites réelles », « TP 1 · … »),
-- for previous and next at the bottom of the page: Quarto writes there the text of the menu,
-- short (« TP 1 »). A JSON object, page -> title, that ocots-style (chrome.html) reads.
local function page_titles(files)
  local titles = {}
  for _, f in ipairs(files) do
    local r = entries[f.label]
    if r and f.page and f.title then
      titles[f.page] = r.name .. " " .. r.number .. " · " .. f.title
    end
  end
  local json = pandoc.json.encode(titles):gsub("</", "<\\/")
  return html('<script type="application/json" id="ocots-page-titles">' .. json .. "</script>")
end

-- The pages of a practical work in each of its programming languages, for the script that
-- keeps the language of the reader from one practical work to the next (tp-language.html): a
-- JSON object, default page -> language -> page, for the practical works in several languages.
local function tp_pages(files)
  local pages, any = {}, false
  for _, f in ipairs(files) do
    local variants = f["programming-pages"]
    if f.kind == "tp" and variants and f["programming-languages"]
        and #f["programming-languages"] > 1 then
      pages[f.page] = variants
      any = true
    end
  end
  if not any then return nil end
  local json = pandoc.json.encode(pages):gsub("</", "<\\/")
  return html('<script type="application/json" id="ocots-tp-pages">' .. json .. "</script>")
end

---------------------------------------------------------------- document

-- A tutorial includes its exercises from the course: ::: {exercise="exo:..."} becomes the
-- exercise, with its answers, read from the file of its chapter. The answers are shown only
-- when this edition gives the solutions of the tutorial (its own setting: the poly may
-- publish them and the tutorial not, during the term): shows_answers.
local course_ast = {}
local function course_blocks(file)
  if not course_ast[file] then
    local f = io.open(root .. "/content/" .. file, "r")
    if not f then error("ocots.lua: cannot read content/" .. file) end
    course_ast[file] = pandoc.read(f:read("a"), "markdown").blocks
    f:close()
  end
  return course_ast[file]
end

local function include_exercises(blocks)
  local out = pandoc.List()
  for _, b in ipairs(blocks) do
    local target = b.t == "Div" and b.attributes["exercise"]
    if target then
      for _, x in ipairs(course_blocks(entries[target].file)) do
        -- with its answers: shown only when the tutorial gives its solutions
        if x.t == "Div" and x.identifier == target then out:insert(x) end
      end
    else
      out:insert(b)
    end
  end
  return out
end

-- The titles of the appendices: chapters in a book, sections in an article.
local function appendix_title(level, text, label)
  local names = poly_chapters and { "chapter", "section" } or { "section", "subsection" }
  return latexb("\\" .. names[level] .. "{" .. text .. "}\\label{" .. label .. "}")
end

-- The appendix "Formalisation in Lean": one entry per linked statement, in order. The
-- namespace shared by all the declarations and their directory are said once.
local function lean_appendix_blocks()
  local ns = nil
  for _, a in ipairs(lean_appendix) do
    for _, d in ipairs(a.lean.declarations) do
      local first = d.name:match("^([^.]+)%.")
      if ns == nil then ns = first or false elseif ns ~= first then ns = false end
    end
  end
  local dir = ns and ("lean/" .. ns .. "/") or "lean/"
  local out = pandoc.List({ appendix_title(1, S["lean-appendix"], "app:lean"), latexb("\\begingroup\\sloppy") })
  out:insert(pandoc.Para(lean_text("lean-intro", {
    lean = lean_version(), mathlib = lean_setting.mathlib, directory = "`" .. dir .. "`",
    mark = "`\\ocotsleanmark{app:lean}`{=latex}", axioms = code_list(lean_setting.axioms) })))
  for _, a in ipairs(lean_appendix) do
    local r = entries[a.label]
    local line = pandoc.List({ latex("\\medskip\\noindent\\textbf{" .. named_ref(r.name, a.label)
                                     .. "}\\label{lean:" .. a.label .. "}\\quad ") })
    for i, d in ipairs(a.lean.declarations) do
      if i > 1 then line:insert(pandoc.Str("; ")) end
      -- the file, below the directory given in the introduction when it is there
      local file = d.file:sub(1, #dir) == dir and d.file:sub(#dir + 1) or d.file
      line:extend({ pandoc.Code(ns and d.name:sub(#ns + 2) or d.name), pandoc.Str(" ("), pandoc.Code(file),
                    latex(", l.~" .. math.floor(d.first) .. "--" .. math.floor(d.last) .. ")") })
    end
    line:insert(pandoc.Str("."))
    out:insert(pandoc.Para(line))
    if a.note then out:extend(a.note) end
  end
  out:insert(latexb("\\endgroup"))
  return out
end

local function appendix_blocks()
  local out = pandoc.List()
  if #appendix == 0 and #lean_appendix == 0 then return out end
  out:insert(latexb("\\appendix"))
  if #appendix > 0 then out:insert(appendix_title(1, S.proofs, "app:proofs")) end
  for _, a in ipairs(appendix) do
    local r = entries[a.target]
    out:insert(appendix_title(2, "\\texorpdfstring{" .. S["proof-of"] .. " " .. r.name .. "~\\ref{" .. a.target
                              .. "}}{" .. S["proof-of"] .. " " .. r.name .. " " .. r.number .. "}", "app:" .. a.label))
    out:extend(wrap(latexb("\\begin{proof}[" .. S.proof .. "]"), a.blocks, latexb("\\end{proof}")))
  end
  if #lean_appendix > 0 then out:extend(lean_appendix_blocks()) end
  return out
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

-- Dans les transparents, reveal.js fait un transparent de ce qui précède le premier titre :
-- le bloc des macros va avant les transparents, au début du corps de la page.
local function macros_before_slides(text)
  local escaped = text:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;")
  quarto.doc.include_text("before-body",
    '<div class="ocots-macros" style="display:none">\\[' .. escaped .. '\\]</div>')
end

-- The math plugin of reveal.js that Quarto loads is written for MathJax 2, and with
-- `html-math-method: mathjax` it loads MathJax 3, which has no MathJax.Hub: the plugin stopped
-- on an error. MathJax 3 typesets the page by itself, so this Hub ignores the settings and the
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

-- The review build: what the author must know about this page, at its top.
local function review_block(numbering)
  local blocks = pandoc.List()
  for _, f in ipairs(numbering.files) do
    if f.page == recorded_page and f.status == "draft" then
      blocks:insert(pandoc.Para({ pandoc.Strong(S.draft), pandoc.Space(),
        pandoc.Str(S["draft-text"]) }))
    end
  end
  local items = pandoc.List()
  for _, w in ipairs(review.warnings) do
    local page = w.page ~= pandoc.json.null and w.page or "index.html"
    if page == recorded_page then items:insert({ pandoc.Plain(w.text) }) end
  end
  if #items > 0 then
    blocks:insert(pandoc.Para(S.warnings))
    blocks:insert(pandoc.BulletList(items))
  end
  if #blocks == 0 then return nil end
  return pandoc.Div(blocks, { class = "ocots-rv-page" })
end

-- The slides: a title slide per part and section, then one slide per brick shown, titled
-- by its subsection, under the title of its part or section in small (as the slides of the
-- template), with a link to the brick on the site. Everything else is left out.
-- The slides written on their own (a slides file of a chapter, tools/assembler/assembler/
-- slides.py): # the chapter, ## a section, ### a slide; their bricks are included from the
-- course, ::: {include="label" proof="..."}, and keep their number; ::: opening, invite,
-- flash, skills, idea and {simplifies="label"} are the recurring elements of the slides.
local function brick_div(label, proof)
  local file = entries[label] and entries[label].file
  if not file then error("ocots.lua: the slides include " .. label .. ", which has no file") end
  local brick, proof_div
  for _, x in ipairs(course_blocks(file)) do
    if x.t == "Div" and x.identifier == label then brick = x end
    if x.t == "Div" and x.attributes["proof-of"] == label then proof_div = x end
  end
  if not brick then error("ocots.lua: " .. label .. " is not in content/" .. file) end
  if proof == "poly" then
    local e = entries[label]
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
  local e = entries[target]
  local title, body = nil, pandoc.List()
  for _, b in ipairs(div.content) do
    if b.t == "Header" and not title then title = b.content else body:insert(b) end
  end
  if is_latex then  -- the unnumbered box of the template, the statement it simplifies in its title
    local t = (title and (inlines_to_latex(title) .. " ") or "") .. "(" .. S["special-case"] .. " "
              .. e.name .. "~" .. e.number .. ")"
    local kind = bricks[target].kind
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
                    { class = "ocots-box ocots-" .. bricks[target].kind .. " ocots-simplified" })
end

-- An invite or a flash question: what is asked, then, after a pause, its answer (its
-- ::: answer divs and the proofs of the statements it includes).
local function asked(div, class, words)
  local shown, answer = pandoc.List(), pandoc.List()
  for _, b in ipairs(div.content) do
    if b.t == "Div" and b.classes:includes("answer") then
      answer:extend(expand_slide(b.content))
    elseif b.t == "Div" and b.attributes["include"] then
      local brick, proof = brick_div(b.attributes["include"], b.attributes["proof"])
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
      local brick, proof = brick_div(b.attributes["include"], b.attributes["proof"])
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
      local r = entries[b.identifier]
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
      local r = entries[b.identifier]
      if b.level == 1 then
        out:insert(b)
        context = pandoc.utils.stringify(b.content)
        crumb = context
      elseif b.level == 2 then
        context = (r and (r.number .. " ") or "") .. pandoc.utils.stringify(b.content)
      end
    elseif b.t == "Div" then
      local label = brick_of(b)
      local d = label and decisions[label]
      if d and not d.omit then
        local r = entries[label] or entries[label:gsub("^proof:", "")]
        local site = r and (r.page .. "#" .. (entries[label] and label or label:gsub("^proof:", ""))) or ""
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

local function beamer_blocks(blocks)
  local out = pandoc.List()
  local open = false
  local function close()
    if open then out:insert(latexb("\\end{slide}")) end
    open = false
  end
  for _, b in ipairs(blocks) do
    if b.t == "Header" and b.level == 1 and not b.classes:includes("ocots-slide-section") then
      close()
      local r = entries[b.identifier:gsub("^slides%-", ""):gsub("%-", ":", 1)]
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

---------------------------------------------------------------- activities

local function escape_html(s)
  return (s:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"):gsub('"', "&quot;"))
end

local function activity_card(a)
  return html('<a class="activite dans-le-cours" href="' .. a.page .. '"><img src="' .. a.image
    .. '" alt=""><span class="activite-corps"><span class="activite-type"><b>'
    .. escape_html(S["activity-" .. a.type]) .. "</b> · " .. string.format("%d", a.minutes) .. " min</span>"
    .. '<span class="activite-titre">' .. escape_html(a.title) .. "</span>"
    .. '<span class="activite-resume">' .. escape_html(a.summary) .. "</span></span></a>")
end

-- A title is plain text (« Atelier ε–N »); pdflatex has no Greek letter outside a formula.
local GREEK = { ["α"] = "alpha", ["β"] = "beta", ["γ"] = "gamma", ["δ"] = "delta",
  ["ε"] = "varepsilon", ["ζ"] = "zeta", ["η"] = "eta", ["θ"] = "theta", ["ι"] = "iota",
  ["κ"] = "kappa", ["λ"] = "lambda", ["μ"] = "mu", ["ν"] = "nu", ["ξ"] = "xi", ["π"] = "pi",
  ["ρ"] = "rho", ["σ"] = "sigma", ["τ"] = "tau", ["υ"] = "upsilon", ["φ"] = "varphi",
  ["χ"] = "chi", ["ψ"] = "psi", ["ω"] = "omega", ["Γ"] = "Gamma", ["Δ"] = "Delta",
  ["Θ"] = "Theta", ["Λ"] = "Lambda", ["Ξ"] = "Xi", ["Π"] = "Pi", ["Σ"] = "Sigma",
  ["Φ"] = "Phi", ["Ψ"] = "Psi", ["Ω"] = "Omega" }

local function title_inlines(title)
  if is_html then return pandoc.List({ pandoc.Str(title) }) end
  local out, text = pandoc.List(), ""
  for _, code in utf8.codes(title) do
    local c = utf8.char(code)
    if GREEK[c] then
      if text ~= "" then out:insert(pandoc.Str(text)) end
      out:insert(pandoc.Math("InlineMath", "\\" .. GREEK[c]))
      text = ""
    else
      text = text .. c
    end
  end
  if text ~= "" then out:insert(pandoc.Str(text)) end
  return out
end

-- « À faire sur le site : Atelier ε–N. » ; on paper the address follows on a line of its own,
-- without its scheme, on a slide the title is the link.
local function activity_note(list, printed)
  local out = pandoc.List({ pandoc.Str(S["activity-note"]), pandoc.Space() })
  for i, a in ipairs(list) do
    if i > 1 then out:extend({ pandoc.Str(","), pandoc.Space() }) end
    local title = title_inlines(a.title)
    local address = is_html and a.page or a.url
    if printed or not address then
      out:extend(title)
      if address then
        out:extend({ pandoc.Str("."), pandoc.LineBreak(),
                     latex("\\href{" .. address .. "}{\\nolinkurl{" .. address:gsub("^https?://", "") .. "}}") })
        return out
      end
    else
      out:insert(pandoc.Link(title, address, "", is_html and { target = "_blank" } or {}))
    end
  end
  out:insert(pandoc.Str("."))
  return out
end

-- Where a footnote goes: the paragraph before the activity, in its section, whatever the
-- boxes between them; not a paragraph that ends with a displayed equation.
local function paragraph_before(blocks)
  for i = #blocks, 1, -1 do
    local b = blocks[i]
    if b.t == "Header" then return nil end
    if b.t == "Para" then
      local last = b.content[#b.content]
      if last and last.t == "Math" and last.mathtype == "DisplayMath" then return nil end
      return b
    end
  end
end

-- Two activities after the same paragraph share its footnote, one paragraph each: the marks
-- of two footnotes side by side, 2 and 3, read as 23.
local function place_activities(blocks)
  local out = pandoc.List()
  local noted, notes  -- the last paragraph with a footnote, and the paragraphs of that footnote
  for _, b in ipairs(blocks) do
    local name = b.t == "Div" and b.attributes["activity"]
    if not name then
      out:insert(b)
    else
      local a = activities:find_if(function(x) return x.name == name end)
      if a and is_html then
        local content = pandoc.List(b.content)
        content:insert(activity_card(a))
        out:insert(pandoc.Div(content, { id = "activite-" .. name, class = "activite-bloc" }))
      elseif a and is_latex then
        local note, before = activity_note({ a }, true), paragraph_before(out)
        if before and before == noted then
          notes:insert(pandoc.Para(note))
          before.content[#before.content] = pandoc.Note(notes)
        elseif before then
          noted, notes = before, pandoc.List({ pandoc.Para(note) })
          before.content:insert(pandoc.Note(notes))
        else
          out:insert(pandoc.Para(note))
        end
      end  -- not in this language, or a notebook: nothing
    end
  end
  return out
end

-- The slides: the note on the first slide that shows the statement, at its end in HTML.
local function slides_with_activities(blocks)
  local out, slide, noted = pandoc.List(), pandoc.List(), {}
  local function close()
    local here = pandoc.List()
    pandoc.Div(slide):walk({ Div = function(d)
      for _, a in ipairs(activities) do
        if a.about == d.identifier and not noted[a.name] then
          noted[a.name] = true
          here:insert(a)
        end
      end
    end })
    out:extend(slide)
    if #here > 0 and is_latex and slide[1].t == "Header" then
      -- in PDF, on the line of the section, above the title: a full slide has no room below
      slide[1].content:insert(pandoc.Span(activity_note(here), { class = "ocots-slide-activities" }))
    elseif #here > 0 then
      out:insert(pandoc.Div({ pandoc.Para(activity_note(here)) }, { class = "ocots-activities" }))
    end
    slide = pandoc.List()
  end
  for _, b in ipairs(blocks) do
    if b.t == "Header" or b.t == "HorizontalRule" then close() end
    slide:insert(b)
  end
  close()
  return out
end

-- The spaces inside « … » do not break in the PDFs: a guillemet is never alone at the end or
-- at the start of a line. The sources keep an ordinary space.
local function guillemets(inlines)
  for i, x in ipairs(inlines) do
    if x.t == "Space" or x.t == "SoftBreak" then
      local before, after = inlines[i - 1], inlines[i + 1]
      if (before and before.t == "Str" and before.text:match("«$"))
         or (after and after.t == "Str" and after.text:match("^»")) then
        inlines[i] = pandoc.Str("\u{a0}")
      end
    end
  end
  return inlines
end

local function Pandoc(doc)
  local meta = doc.meta
  view = pandoc.utils.stringify(meta["ocots-view"] or "")
  if view == "" then return nil end
  local dir = pandoc.utils.stringify(meta["ocots-assembly"])
  local numbering = read_json(dir .. "/numbering.json")
  entries, bricks = numbering.entries, numbering.bricks
  lean_setting = numbering.lean
  citations = numbering.citations or {}
  if numbering.citations then
    local file = assert(io.open(dir .. "/references.json", "r"))
    references = pandoc.read(file:read("a"), "json").blocks
    file:close()
  end
  if numbering.lang then
    for k, v in pairs(numbering.lang.strings) do S[k] = v end
    part_name = numbering.lang.names.part
  end
  local choices = read_json(dir .. "/view-" .. view .. ".json")
  decisions, lean_print = choices.decisions, choices.lean or "none"
  local f = io.open(dir .. "/view-slides.json", "r")
  if f then
    f:close()
    slide_decisions = read_json(dir .. "/view-slides.json").decisions
  end
  if is_html and meta["ocots-review"] then review = read_json(dir .. "/review.json") end
  current_page = pandoc.utils.stringify(meta["ocots-page"] or "")
  recorded_page = current_page
  for _, f in ipairs(numbering.files) do
    for _, page in pairs(f["programming-pages"] or {}) do
      if page == current_page then recorded_page = f.page end
    end
  end
  if meta["ocots-files"] then
    doc_files = {}
    for _, f in ipairs(meta["ocots-files"]) do doc_files[pandoc.utils.stringify(f)] = true end
  end

  for _, f in ipairs(numbering.files) do
    if f.kind == "section" or f.kind == "part" then course_files[f.file] = true end
  end
  for _, f in ipairs(numbering.files) do
    if f.kind == "td" and (f.page == recorded_page or (doc_files and doc_files[f.file])) then
      td_numbers = f.exercises or {}
      td_solutions = f.with_solutions
    end
    -- an exam is laid out as a tutorial, with exercises of its own
    if f.kind == "exam" and (f.page == recorded_page or (doc_files and doc_files[f.file])) then
      td_numbers, exam = {}, f
    end
    if f.kind == "tp" and (f.page == recorded_page or (doc_files and doc_files[f.file])) then
      tp_document = true
    end
  end
  in_poly = is_latex and not td_numbers and view ~= "slides"

  if is_html and view == "site" then doc = index_anchors(doc) end

  local kept = pandoc.List()
  for _, b in ipairs(doc.blocks) do
    if references and b.t == "Div" and b.identifier == "refs" then b = references[1] end
    local id = b.t == "Div" and b.identifier:match("^ocots%-interactive%-(.*)$")
    if id then
      interactive[id:gsub("^(%a+)%-", "%1:")] = b.content
    else
      kept:insert(b)
    end
  end
  doc.blocks = kept

  if td_numbers then doc.blocks = include_exercises(doc.blocks) end
  if not is_html then
    -- a PDF or a notebook of a translation: a note under the title of each part given in its
    -- original language (the site has its banner); a tutorial has no title: first
    local untranslated = {}
    for _, f in ipairs(numbering.files) do
      if f.untranslated then untranslated[f.label] = true end
    end
    local note = pandoc.Para({ pandoc.Emph({ pandoc.Str(S["untranslated-part"]) }) })
    local blocks = pandoc.List()
    for _, b in ipairs(doc.blocks) do
      blocks:insert(b)
      if b.t == "Header" and untranslated[b.identifier] then
        if b.level == 1 and entries[b.identifier] and (entries[b.identifier].kind == "td"
                                                       or entries[b.identifier].kind == "tp"
                                                       or entries[b.identifier].kind == "exam") then
          blocks:insert(1, note)
        else
          blocks:insert(note)
        end
      end
    end
    doc.blocks = blocks
  end
  activities = pandoc.List(numbering.activities or {})
  if view == "slides" then
    doc.blocks = slides_with_activities(slide_blocks(doc.blocks))
  else
    doc.blocks = place_activities(doc.blocks)
  end
  if view == "slides" and is_latex then doc.blocks = beamer_blocks(doc.blocks) end
  if is_ipynb and meta["ocots-macros"] then
    notebook_macros = read_macros(pandoc.utils.stringify(meta["ocots-macros"]))
  end
  doc = doc:walk({ Cite = Cite, Span = Span, Math = Math })
  -- the poly is decided before this walk: the spans use it for the index
  poly_chapters = in_poly and ((meta["top-level-division"] ~= nil
                  and pandoc.utils.stringify(meta["top-level-division"]) == "chapter")
                  or PANDOC_WRITER_OPTIONS.top_level_division == "top-level-chapter")
  if is_html and view == "site" then collect_explorers(doc.blocks) end
  doc = doc:walk({ Div = Div, Header = Header })
  if exam_note then doc.meta["exam-note"] = exam_note end
  if is_html and view == "site" then langs_beside_title(doc.blocks) end

  if is_latex then
    -- the appendix goes before the references, or at the end when there are none
    local at = #doc.blocks + 1
    for i, b in ipairs(doc.blocks) do
      if b.t == "Header" and b.classes:includes("unnumbered") and pandoc.utils.stringify(b) == S.references then
        at = i
        break
      end
    end
    local blocks = pandoc.List({ table.unpack(doc.blocks, 1, at - 1) })
    if solutions_printed then
      -- the solutions recorded since the beginning, with a heading per chapter
      blocks:insert(1, latexb("\\ocotscollectsolutions[headings=chapter]"))
      blocks:insert(latexb("\\chapter*{" .. S.solutions .. "}\\addcontentsline{toc}{chapter}{"
                           .. S.solutions .. "}\\adjustmtc\\ocotsprintsolutions"))
    end
    blocks:extend(quiz_answers_blocks())
    blocks:extend(appendix_blocks())
    -- at the end of the poly: the references, then the index
    local final = { table.unpack(doc.blocks, at) }
    if in_poly and (index_used or (poly_chapters and #final > 0)) then
      blocks:insert(latexb("\\backmatter"))
    end
    if poly_chapters and #final > 0 then
      table.insert(final, 2, latexb("\\markboth{" .. S.references .. "}{" .. S.references .. "}"))
    end
    blocks:extend(final)
    if in_poly and index_used then blocks:insert(latexb("\\printindex")) end
    doc.blocks = blocks
    -- last: a text read before (an index entry) has the spaces of the source
    doc = doc:walk({ Inlines = guillemets })
  end
  if is_html and view == "slides" then mathjax_hub_for_slides() end
  if is_html and meta["ocots-macros"] then
    local text = macros_text(pandoc.utils.stringify(meta["ocots-macros"]))
    if text and view == "slides" then
      macros_before_slides(text)
    elseif text then
      doc.blocks:insert(1, macros_block(text))
    end
    local notes = review and review_block(numbering)
    if notes then doc.blocks:insert(2, notes) end
    -- the same page in the other languages of the site (numbering.json, lang.alternates)
    local others = numbering.lang and numbering.lang.alternates
    if view == "site" and others and #others > 0 then
      local links = {}
      for _, a in ipairs(others) do
        -- a page that this language does not have: its home page
        local page = pandoc.List(a.missing or {}):includes(current_page) and "index.html" or current_page
        links[#links + 1] = '<a href="' .. a.prefix .. page .. '" hreflang="' .. a.language
                            .. '" lang="' .. a.language .. '">' .. a.name .. "</a>"
      end
      doc.blocks:insert(2, html('<p class="ocots-lang">' .. table.concat(links, " · ") .. "</p>"))
    end
    -- expand or collapse every foldable block: the button of the bar (ocots-style,
    -- chrome.html), no toolbar in the page
  end
  if is_html and view == "site" then
    doc.blocks:insert(page_titles(numbering.files))
    local pages = tp_pages(numbering.files)
    if pages then doc.blocks:insert(pages) end
  end
  return doc
end

return { { Pandoc = Pandoc } }
