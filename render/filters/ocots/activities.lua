-- The activities placed in a chapter: a card on the site, a note in a PDF and on the slides.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")

local is_latex, is_html = state.is_latex, state.is_html
local latex, html, french_text = helpers.latex, helpers.html, helpers.french_text

local function escape_html(s)
  return (s:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"):gsub('"', "&quot;"))
end

local function activity_card(a)
  return html('<a class="activite dans-le-cours" href="' .. a.page .. '"><img src="' .. a.image
    .. '" alt=""><span class="activite-corps"><span class="activite-type"><b>'
    .. escape_html(S["activity-" .. a.type]) .. "</b> · " .. string.format("%d", a.minutes) .. " min</span>"
    .. '<span class="activite-titre">' .. escape_html(french_text(a.title)) .. "</span>"
    .. '<span class="activite-resume">' .. escape_html(french_text(a.summary)) .. "</span></span></a>")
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

-- What follows a title in a note, unless it has its own punctuation (« Jusqu'où ? »).
local function after_title(title, mark)
  return title:match("[%.!%?]$") and "" or mark
end

-- « Sur le site : Atelier ε–N, exemple.org/a/epsilon » ; on paper the address follows the
-- title, without its scheme, on a slide the title is the link.
local function activity_note(list, printed)
  local out = pandoc.List({ pandoc.Str(S["activity-note"]), pandoc.Space() })
  for i, a in ipairs(list) do
    if i > 1 then out:extend({ pandoc.Str(","), pandoc.Space() }) end
    local title = title_inlines(a.title)
    local address = is_html and a.page or a.url
    if printed or not address then
      out:extend(title)
      if address then
        out:extend({ pandoc.Str(after_title(a.title, ",")), pandoc.Space(),
                     latex("\\href{" .. address .. "}{\\nolinkurl{" .. address:gsub("^https?://", "") .. "}}") })
        return out
      end
    else
      out:insert(pandoc.Link(title, address, "", is_html and { target = "_blank" } or {}))
    end
  end
  out:insert(pandoc.Str(after_title(list[#list].title, ".")))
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
      local a = state.activities:find_if(function(x) return x.name == name end)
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
      for _, a in ipairs(state.activities) do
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

return {
  place_activities = place_activities,
  slides_with_activities = slides_with_activities,
}
