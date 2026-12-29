-- What every part of the filter uses: raw LaTeX and HTML, lists of blocks, files, and the
-- numbers and links of the references.

local state = require("ocots.state")
local S = require("ocots.words")

local function latex(s) return pandoc.RawInline("latex", s) end

local function latexb(s) return pandoc.RawBlock("latex", s) end

local function html(s) return pandoc.RawBlock("html", s) end

-- A plain text that becomes raw HTML, with the spaces of French (french_spaces, inlines.lua).
local function french_text(s)
  if not (state.is_html and state.french) then return s end
  return (s:gsub(" ([:;?!])", "\u{a0}%1"):gsub(" »", "\u{a0}»"):gsub("« ", "«\u{a0}"))
end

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

local root = ".."              -- the repository, seen from render/

local function read_file(path)
  local f = io.open(root .. "/" .. path, "r")
  if not f then error("ocots.lua: missing " .. path) end
  local text = f:read("a")
  f:close()
  return text
end

-- \setcounter so that the next \refstepcounter gives the assembler's number.
local function impose(entry)
  local set = string.format("\\setcounter{%s}{%d}", entry.counter, entry.value - 1)
  if state.view == "slides" and entry.number then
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
  local d = state.slide_decisions and state.slide_decisions[label]
  return d ~= nil and not d.omit
end

local function ref_href(label, r)
  if state.supplement and r.page == state.supplement.page then
    return r.page .. "#nameddest=" .. label  -- a PDF
  end
  if state.view == "slides" then
    -- pandoc writes an internal link of reveal.js #/id: the id alone here
    if state.bricks[label] and on_slide(label) then return "#" .. slide_id(label) end
    return r.page .. "#" .. label  -- the site
  end
  if r.page == state.recorded_page then return "#" .. label end
  return r.page .. "#" .. label
end

-- The entry of an exercise in this document: in a tutorial, its number there, and the
-- entry of the course (its origin); elsewhere, the entry of the course.
local function exercise_entry(label)
  local e = state.entries[label]
  local n = state.td_numbers and state.td_numbers[label]
  if not n then return e, nil end
  return { name = e.name, number = string.format("%d", n), value = n, counter = e.counter,
           page = e.page, file = e.file }, e
end

local function of_course(r)
  return ref_text(r) .. " " .. S["of-course"]
end

-- Between the course and its supplement, two documents numbered apart: "Théorème A.1.2 des
-- Compléments" from the course, "Théorème 1.2.3 du poly" from the supplement. nil for a
-- reference that stays in its document. A PDF leads there through the site, when there is one.
local function other_document(label, r)
  if not state.supplement or (state.doc_files and state.doc_files[r.file]) then return nil end
  local there = r.page == state.supplement.page
  if not there and not (state.in_supplement and state.course_files[r.file]) then return nil end
  local text = there and ref_text(r) .. " " .. S["of-supplement"] or of_course(r)
  local address = r.page .. (there and "#nameddest=" or "#") .. label
  if state.is_html then return pandoc.Link(text, address, "", { class = "ocots-ref" }) end
  local site = state.supplement.site
  return site and pandoc.Link(text, site .. "/" .. address) or pandoc.Str(text)
end

local function omitted(label)
  local d = state.decisions[label]
  return d ~= nil and d.omit
end

-- The name of an unnumbered box or of a proof, as the template composes it: a full stop
-- after it, unless it already ends with strong punctuation.
local function point_after(name)
  return name .. (name:match("[%.%!%?:]$") and "" or ".")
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

return {
  latex = latex,
  latexb = latexb,
  html = html,
  french_text = french_text,
  wrap = wrap,
  named_ref = named_ref,
  concat = concat,
  inlines_to_latex = inlines_to_latex,
  read_json = read_json,
  root = root,
  read_file = read_file,
  impose = impose,
  ref_text = ref_text,
  slide_id = slide_id,
  ref_href = ref_href,
  exercise_entry = exercise_entry,
  of_course = of_course,
  other_document = other_document,
  omitted = omitted,
  point_after = point_after,
  lead_words = lead_words,
}
