-- A brick of the course (a statement, an example, a proof): its parts, its box, its variants.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local lean = require("ocots.lean")

local is_latex = state.is_latex
local latex, latexb, html, wrap = helpers.latex, helpers.latexb, helpers.html, helpers.wrap
local named_ref, concat = helpers.named_ref, helpers.concat
local inlines_to_latex, impose = helpers.inlines_to_latex, helpers.impose
local point_after = helpers.point_after
local lean_badge_html = lean.lean_badge_html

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
  local b = state.bricks[div.identifier]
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
  local e = entry or state.entries[label]
  local lean = state.bricks[label] and state.bricks[label].lean
  if is_latex then
    if lean then
      if state.lean_print == "appendix" then
        state.lean_appendix:insert({ label = label, lean = lean, note = note })
        title = concat(title or {}, { latex("\\ocotsleanmark{lean:" .. label .. "}") })
      elseif state.lean_print == "mark" then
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
      state.appendix:insert({ label = label, target = target, blocks = variants[d.appendix] })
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

return {
  parts = parts,
  brick_of = brick_of,
  details = details,
  qed_here = qed_here,
  render_statement = render_statement,
  variant_name = variant_name,
  tabs = tabs,
  render_proof = render_proof,
}
