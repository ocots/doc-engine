-- The appendices of a PDF: the proofs sent there, and the formalisation in Lean.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local lean = require("ocots.lean")

local latex, latexb, wrap = helpers.latex, helpers.latexb, helpers.wrap
local named_ref = helpers.named_ref
local lean_version, lean_text, code_list = lean.lean_version, lean.lean_text, lean.code_list

-- The titles of the appendices: chapters in a book, sections in an article.
local function appendix_title(level, text, label)
  local names = state.poly_chapters and { "chapter", "section" } or { "section", "subsection" }
  return latexb("\\" .. names[level] .. "{" .. text .. "}\\label{" .. label .. "}")
end

-- The appendix "Formalisation in Lean": one entry per linked statement, in order. The
-- namespace shared by all the declarations and their directory are said once.
local function lean_appendix_blocks()
  local ns = nil
  for _, a in ipairs(state.lean_appendix) do
    for _, d in ipairs(a.lean.declarations) do
      local first = d.name:match("^([^.]+)%.")
      if ns == nil then ns = first or false elseif ns ~= first then ns = false end
    end
  end
  local dir = ns and ("lean/" .. ns .. "/") or "lean/"
  local out = pandoc.List({ appendix_title(1, S["lean-appendix"], "app:lean"), latexb("\\begingroup\\sloppy") })
  out:insert(pandoc.Para(lean_text("lean-intro", {
    lean = lean_version(), mathlib = state.lean_setting.mathlib, directory = "`" .. dir .. "`",
    mark = "`\\ocotsleanmark{app:lean}`{=latex}", axioms = code_list(state.lean_setting.axioms) })))
  for _, a in ipairs(state.lean_appendix) do
    local r = state.entries[a.label]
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
  if #state.appendix == 0 and #state.lean_appendix == 0 then return out end
  -- the chapters of the supplement already have letters: its appendices take the next ones
  if not state.in_supplement then out:insert(latexb("\\appendix")) end
  if #state.appendix > 0 then out:insert(appendix_title(1, S.proofs, "app:proofs")) end
  for _, a in ipairs(state.appendix) do
    local r = state.entries[a.target]
    out:insert(appendix_title(2, "\\texorpdfstring{" .. S["proof-of"] .. " " .. r.name .. "~\\ref{" .. a.target
                              .. "}}{" .. S["proof-of"] .. " " .. r.name .. " " .. r.number .. "}", "app:" .. a.label))
    out:extend(wrap(latexb("\\begin{proof}[" .. S.proof .. "]"), a.blocks, latexb("\\end{proof}")))
  end
  if #state.lean_appendix > 0 then out:extend(lean_appendix_blocks()) end
  return out
end

return {
  appendix_blocks = appendix_blocks,
}
