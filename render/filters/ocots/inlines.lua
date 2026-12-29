-- What is inside the text: citations, cross-references, marks of the index, equations, and the
-- spaces that do not break.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local macros = require("ocots.macros")

local is_latex, is_html, is_ipynb = state.is_latex, state.is_html, state.is_ipynb
local latex, named_ref, ref_text = helpers.latex, helpers.named_ref, helpers.ref_text
local ref_href, of_course, omitted = helpers.ref_href, helpers.of_course, helpers.omitted
local other_document = helpers.other_document
local expand_macros = macros.expand_macros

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
    local n = string.format("%d", state.citations[c.id])
    if state.in_poly then
      out:insert(latex("\\citeproc{ref-" .. c.id .. "}{" .. n .. "}"))
    elseif is_html then
      out:insert(pandoc.Link(n, (state.current_page == "bibliographie.html" and "" or "bibliographie.html")
                             .. "#ref-" .. c.id, "", { class = "ocots-ref" }))
    else
      out:insert(pandoc.Str(n))
    end
    out:extend(c.suffix)
  end
  out:insert(pandoc.Str("]"))
  if state.td_numbers and not is_html then
    out:extend({ pandoc.Space(), pandoc.Str(S["of-course"]) })
  end
  return out
end

-- A subsection where its number is not shown (the site): Section « Its title », the formulas
-- of the title included.
local function named_by_title(r)
  local out = pandoc.List({ pandoc.Str(r.name .. "\u{a0}") })
  local before, after = S.quoted:match("^(.-){title}(.*)$")
  out:insert(pandoc.Str(before))
  out:extend(pandoc.utils.blocks_to_inlines(pandoc.read(r.title, "markdown-smart").blocks))
  out:insert(pandoc.Str(after))
  return out
end

-- Cross-references: @thm:adjoint (pandoc Cite) -> "Theorem 1.4", link or \ref.
local Cite
Cite = function(cite)
  -- pandoc reads "@thm:adjoint [@book]" as one citation, whose first item is in the text
  local first = cite.citations[1]
  if #cite.citations > 1 and first.mode == "AuthorInText" and state.entries[first.id]
     and state.citations[cite.citations[2].id] then
    local out = Cite(pandoc.Cite({}, { first }))
    out:insert(pandoc.Space())
    out:extend(Cite(pandoc.Cite({}, { table.unpack(cite.citations, 2) })))
    return out
  end
  local bibliographic = 0
  for _, c in ipairs(cite.citations) do
    if state.citations[c.id] then
      bibliographic = bibliographic + 1
    elseif not state.entries[c.id] then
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
    local r = state.entries[c.id]
    if i > 1 then out:insert(pandoc.Str(", ")) end
    local n = state.td_numbers and state.td_numbers[c.id]
    local elsewhere = not n and other_document(c.id, r)
    if elsewhere then
      out:insert(elsewhere)
    elseif n then
      -- an exercise this tutorial includes: its number here
      if is_latex then
        out:insert(latex(named_ref(r.name, c.id)))
      else
        out:insert(pandoc.Link(r.name .. " " .. string.format("%d", n), "#" .. c.id, "",
                               { class = "ocots-ref" }))
      end
    elseif state.td_numbers and state.course_files[r.file] then
      -- from a tutorial, the course: "Exercice 1.4.2 du poly", a link on the site
      if is_html then
        out:insert(pandoc.Link(of_course(r), r.page .. "#" .. c.id, "", { class = "ocots-ref" }))
      else
        out:insert(pandoc.Str(of_course(r)))
      end
    elseif (is_latex or is_ipynb) and state.doc_files and not state.doc_files[r.file] then
      -- another document (the poly, from a tutorial): its number, without a link
      out:insert(pandoc.Str(r.kind == "equation" and ("(" .. r.number .. ")") or ref_text(r)))
    elseif is_latex then
      if r.kind == "equation" then
        out:insert(latex("\\eqref{" .. c.id .. "}"))
      else
        out:insert(latex(named_ref(r.name, c.id)))
      end
    elseif omitted(c.id) and state.view ~= "slides" then
      out:insert(pandoc.Span(ref_text(r), { class = "ocots-ref-omitted",
                                            title = S.omitted }))
    else
      local text = r.kind == "subsection" and is_html and named_by_title(r) or ref_text(r)
      out:insert(pandoc.Link(text, ref_href(c.id, r), "", { class = "ocots-ref" }))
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
    -- a word where it is defined stands out, as on the site (\\keyword, of the template)
    local word = pandoc.List(span.content)
    if def then
      word:insert(1, latex("\\keyword{"))
      word:insert(latex("}"))
    end
    if not state.in_poly then return word end  -- a tutorial or the slides: no index
    local entry = span.attributes["entry"] or escape_index_entry(pandoc.utils.stringify(span.content))
    state.index_used = true
    local out = pandoc.List({ latex("\\index{" .. entry .. (def and "|textbf" or "") .. "}") })
    out:extend(word)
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

-- Equations: $$ \label{eq:x} ... $$ -> equation environment, or \tag in HTML.
local function Math(m)
  if state.notebook_macros then m.text = expand_macros(m.text) end
  if m.mathtype ~= "DisplayMath" then return state.notebook_macros and m or nil end
  local label = m.text:match("\\label{(eq:[^}]+)}")
  if not label then return state.notebook_macros and m or nil end
  local r = state.entries[label]
  if is_latex then
    local body = m.text:gsub("\\label{eq:[^}]+}", ""):gsub("\n%s*\n", "\n")
                       :gsub("^%s+", ""):gsub("%s+$", "")
    return latex(string.format("\\setcounter{equation}{%d}", r.value - 1) .. "\\begin{equation}\\label{"
                 .. label .. "}" .. body .. "\\end{equation}")
  end
  local text = m.text:gsub("\\label{eq:[^}]+}", "\\tag{" .. r.number .. "}")
  return pandoc.Span({ pandoc.Math("DisplayMath", text) }, { id = label, class = "ocots-equation" })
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

-- In French, a page of the site or a slide: neither the spaces inside « … » nor the one before
-- : ; ? ! breaks, so none of these marks is alone at the start of a line. In a PDF, LaTeX does it
-- for the marks. A browser may cut between a formula and such a space: a word joiner (U+2060)
-- between the two forbids it.
local function french_spaces(inlines)
  for i, x in ipairs(inlines) do
    if x.t == "Space" or x.t == "SoftBreak" then
      local before, after = inlines[i - 1], inlines[i + 1]
      local opening = before and before.t == "Str" and before.text:match("«$")
      local mark = after and after.t == "Str" and (after.text:match("^»")
        or (after.text:match("^[:;?!]") and not after.text:match("^[:;?!]+[%w=]")))
      if opening or mark then
        inlines[i] = pandoc.Str((before and before.t == "Math" and "\u{2060}" or "") .. "\u{a0}"
                                .. (after and after.t == "Math" and "\u{2060}" or ""))
      end
    end
  end
  return inlines
end

return {
  Cite = Cite,
  Span = Span,
  index_anchors = index_anchors,
  Math = Math,
  guillemets = guillemets,
  french_spaces = french_spaces,
}
