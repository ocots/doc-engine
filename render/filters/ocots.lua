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

The filter is this file, which reads what the assembler wrote and renders the document, and the
modules of ocots/, one per subject:

  state.lua       what they share about the document; words.lua: the words, in its language
  helpers.lua     raw LaTeX and HTML, numbers and links of the references
  macros.lua      the shared macros            inlines.lua     citations, references, index
  bricks.lua      a statement, a proof         lean.lua        the Lean of a statement
  explorer.lua    the block "Explorer"         figures.lua     the figures
  course.lua      the files of the course      exercises.lua   exercises and solutions
  quiz.lua        the questions                activities.lua  the activities
  render.lua      what a view shows of a div   titles.lua      titles, and what scripts read
  appendix.lua    the appendices of a PDF      slides.lua, beamer.lua   the slides
  tables.lua      the tables of the slides in PDF
]]

-- Quarto and pandoc look for ocots/<module>.lua beside this file.
local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local macros = require("ocots.macros")
local inlines = require("ocots.inlines")
local explorer = require("ocots.explorer")
local course = require("ocots.course")
local quiz = require("ocots.quiz")
local render = require("ocots.render")
local titles = require("ocots.titles")
local appendix = require("ocots.appendix")
local slides = require("ocots.slides")
local beamer = require("ocots.beamer")
local tables = require("ocots.tables")
local activities = require("ocots.activities")
local bibliography = require("ocots.bibliography")

local is_latex, is_html, is_ipynb = state.is_latex, state.is_html, state.is_ipynb
local latexb, html, read_json = helpers.latexb, helpers.html, helpers.read_json
local read_macros, macros_text = macros.read_macros, macros.macros_text
local macros_block, macros_before_slides = macros.macros_block, macros.macros_before_slides
local Cite, Span, index_anchors = inlines.Cite, inlines.Span, inlines.index_anchors
local Math, guillemets, french_spaces = inlines.Math, inlines.guillemets, inlines.french_spaces
local collect_explorers = explorer.collect_explorers
local include_exercises = course.include_exercises
local quiz_answers_blocks = quiz.quiz_answers_blocks
local review_block, Div = render.review_block, render.Div
local Header, langs_beside_title = titles.Header, titles.langs_beside_title
local page_titles, tp_pages, discuss_data = titles.page_titles, titles.tp_pages, titles.discuss_data
local appendix_blocks = appendix.appendix_blocks
local slide_blocks, mathjax_hub_for_slides = slides.slide_blocks, slides.mathjax_hub_for_slides
local beamer_blocks = beamer.beamer_blocks
local place_activities = activities.place_activities
local slides_with_activities = activities.slides_with_activities

local function Pandoc(doc)
  local meta = doc.meta
  state.view = pandoc.utils.stringify(meta["ocots-view"] or "")
  if state.view == "" then return nil end
  state.french = pandoc.utils.stringify(meta.lang or ""):match("^fr") ~= nil
  local dir = pandoc.utils.stringify(meta["ocots-assembly"])
  local references = nil  -- the blocks of the bibliography (references.json)
  local numbering = read_json(dir .. "/numbering.json")
  state.entries, state.bricks = numbering.entries, numbering.bricks
  state.lean_setting = numbering.lean
  state.citations = numbering.citations or {}
  if numbering.citations then
    local file = assert(io.open(dir .. "/references.json", "r"))
    references = pandoc.read(file:read("a"), "json").blocks
    file:close()
    if meta["ocots-references"] then  -- the supplement: only those it cites
      local cited = {}
      for _, key in ipairs(meta["ocots-references"]) do
        cited["ref-" .. pandoc.utils.stringify(key)] = true
      end
      references[1].content = references[1].content:filter(function(b) return cited[b.identifier] end)
    end
    references = bibliography.layout(references, is_html)
  end
  if numbering.lang then
    for k, v in pairs(numbering.lang.strings) do S[k] = helpers.french_text(v) end
    state.part_name = numbering.lang.names.part
  end
  local choices = read_json(dir .. "/view-" .. state.view .. ".json")
  state.decisions, state.lean_print = choices.decisions, choices.lean or "none"
  local f = io.open(dir .. "/view-slides.json", "r")
  if f then
    f:close()
    state.slide_decisions = read_json(dir .. "/view-slides.json").decisions
  end
  if is_html and meta["ocots-review"] then state.review = read_json(dir .. "/review.json") end
  state.current_page = pandoc.utils.stringify(meta["ocots-page"] or "")
  state.recorded_page = state.current_page
  for _, f in ipairs(numbering.files) do
    for _, page in pairs(f["programming-pages"] or {}) do
      if page == state.current_page then state.recorded_page = f.page end
    end
  end
  state.supplement = numbering.supplement
  if meta["ocots-files"] then
    state.doc_files = {}
    for _, f in ipairs(meta["ocots-files"]) do state.doc_files[pandoc.utils.stringify(f)] = true end
  end

  for _, f in ipairs(numbering.files) do
    if f.kind == "section" or f.kind == "part" then state.course_files[f.file] = true end
    if f.kind == "supplement" and state.doc_files and state.doc_files[f.file] then
      state.in_supplement = true
    end
  end
  for _, f in ipairs(numbering.files) do
    if f.kind == "td" and (f.page == state.recorded_page or (state.doc_files and state.doc_files[f.file])) then
      state.td_numbers = f.exercises or {}
      state.td_solutions = f.with_solutions
    end
    -- an exam is laid out as a tutorial, with exercises of its own
    if f.kind == "exam" and (f.page == state.recorded_page or (state.doc_files and state.doc_files[f.file])) then
      state.td_numbers, state.exam = {}, f
    end
    if f.kind == "tp" and (f.page == state.recorded_page or (state.doc_files and state.doc_files[f.file])) then
      state.tp_document = true
    end
  end
  state.in_poly = is_latex and not state.td_numbers and state.view ~= "slides"

  if is_html and state.view == "site" then doc = index_anchors(doc) end

  local kept = pandoc.List()
  for _, b in ipairs(doc.blocks) do
    if references and b.t == "Div" and b.identifier == "refs" then b = references[1] end
    local id = b.t == "Div" and b.identifier:match("^ocots%-interactive%-(.*)$")
    if id then
      state.interactive[id:gsub("^(%a+)%-", "%1:")] = b.content
    else
      kept:insert(b)
    end
  end
  doc.blocks = kept

  if state.td_numbers then doc.blocks = include_exercises(doc.blocks) end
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
        if b.level == 1 and state.entries[b.identifier] and (state.entries[b.identifier].kind == "td"
                                                       or state.entries[b.identifier].kind == "tp"
                                                       or state.entries[b.identifier].kind == "exam") then
          blocks:insert(1, note)
        else
          blocks:insert(note)
        end
      end
    end
    doc.blocks = blocks
  end
  state.activities = pandoc.List(numbering.activities or {})
  if state.view == "slides" then
    doc.blocks = slides_with_activities(slide_blocks(doc.blocks))
  else
    doc.blocks = place_activities(doc.blocks)
  end
  if state.view == "slides" and is_latex then doc.blocks = beamer_blocks(doc.blocks) end
  if is_ipynb and meta["ocots-macros"] then
    state.notebook_macros = read_macros(pandoc.utils.stringify(meta["ocots-macros"]))
  end
  doc = doc:walk({ Cite = Cite, Span = Span, Math = Math })
  -- before the boxes and the titles, some of which become raw HTML
  if is_html and state.french then doc = doc:walk({ Inlines = french_spaces }) end
  -- the poly is decided before this walk: the spans use it for the index
  state.poly_chapters = state.in_poly and ((meta["top-level-division"] ~= nil
                  and pandoc.utils.stringify(meta["top-level-division"]) == "chapter")
                  or PANDOC_WRITER_OPTIONS.top_level_division == "top-level-chapter")
  if is_html and state.view == "site" then collect_explorers(doc.blocks) end
  doc = doc:walk({ Div = Div, Header = Header })
  if state.exam_note then doc.meta["exam-note"] = state.exam_note end
  if is_html and state.view == "site" then langs_beside_title(doc.blocks) end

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
    if state.solutions_printed then
      -- the solutions recorded since the beginning, with a heading per chapter; without
      -- chapters there would be one, "Chapter 0"
      blocks:insert(1, latexb("\\ocotscollectsolutions"
                              .. (state.poly_chapters and "[headings=chapter]" or "")))
      blocks:insert(latexb("\\chapter*{" .. S.solutions .. "}\\addcontentsline{toc}{chapter}{"
                           .. S.solutions .. "}\\adjustmtc\\ocotsprintsolutions"))
    end
    blocks:extend(quiz_answers_blocks())
    blocks:extend(appendix_blocks())
    -- at the end of the poly: the references, then the index
    local final = { table.unpack(doc.blocks, at) }
    if state.in_poly and (state.index_used or (state.poly_chapters and #final > 0)) then
      blocks:insert(latexb("\\backmatter"))
    end
    if state.poly_chapters and #final > 0 then
      table.insert(final, 2, latexb("\\markboth{" .. S.references .. "}{" .. S.references .. "}"))
    end
    blocks:extend(final)
    if state.in_poly and state.index_used then blocks:insert(latexb("\\printindex")) end
    doc.blocks = blocks
    -- last: a text read before (an index entry) has the spaces of the source
    doc = doc:walk({ Inlines = guillemets })
    -- after it: a table without a header becomes LaTeX
    if state.view == "slides" then doc = doc:walk({ Table = tables.slide_table }) end
  end
  if is_html and state.view == "slides" then mathjax_hub_for_slides() end
  if is_html then macros.inline_breaks() end
  if is_html and meta["ocots-macros"] then
    local text = macros_text(pandoc.utils.stringify(meta["ocots-macros"]))
    if text and state.view == "slides" then
      macros_before_slides(text)
    elseif text then
      doc.blocks:insert(1, macros_block(text))
    end
    local notes = state.review and review_block(numbering)
    if notes then doc.blocks:insert(2, notes) end
    -- the same page in the other languages of the site (numbering.json, lang.alternates)
    local others = numbering.lang and numbering.lang.alternates
    if state.view == "site" and others and #others > 0 then
      local links = {}
      for _, a in ipairs(others) do
        -- a page that this language does not have: its home page
        local page = pandoc.List(a.missing or {}):includes(state.current_page) and "index.html" or state.current_page
        links[#links + 1] = '<a href="' .. a.prefix .. page .. '" hreflang="' .. a.language
                            .. '" lang="' .. a.language .. '">' .. a.name .. "</a>"
      end
      doc.blocks:insert(2, html('<p class="ocots-lang">' .. table.concat(links, " · ") .. "</p>"))
    end
    -- expand or collapse every foldable block: the button of the bar (ocots-style,
    -- chrome.html), no toolbar in the page
  end
  if is_html and state.view == "site" then
    doc.blocks:insert(page_titles(numbering.files))
    local pages = tp_pages(numbering.files)
    if pages then doc.blocks:insert(pages) end
    -- not in the review build: its drafts have no page on the public site
    if numbering.discuss and not state.review then doc.blocks:insert(discuss_data(numbering.discuss)) end
  end
  return doc
end

return { { Pandoc = Pandoc } }
