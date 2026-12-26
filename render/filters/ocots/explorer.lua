-- The block "Explorer" of a statement.

local state = require("ocots.state")
local S = require("ocots.words")
local helpers = require("ocots.helpers")
local lean = require("ocots.lean")
local bricks = require("ocots.bricks")

local html, wrap, concat, ref_text = helpers.html, helpers.wrap, helpers.concat, helpers.ref_text
local explorer_id, lean_pane = lean.explorer_id, lean.lean_pane
local parts, brick_of, variant_name = bricks.parts, bricks.brick_of, bricks.variant_name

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
    local brick = label and state.bricks[label]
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
  local target = state.bricks[label].place == "collection" and state.bricks[label].of or nil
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
  local d = div and state.decisions[label]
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
  local hypotheses = state.bricks[target].hypotheses or {}
  local models, counters, per_hypothesis = pandoc.List(), pandoc.List(), {}
  for _, div in ipairs(divs) do
    local drops = state.bricks[div.identifier].drops
    if drops then per_hypothesis[drops] = (per_hypothesis[drops] or 0) + 1 end
  end
  for _, div in ipairs(divs) do
    local label = div.identifier
    local b, d = state.bricks[label], state.decisions[label]
    if not d.omit then
      local title, variants, note = parts(div)
      local body = variants[d.variants[1]]
      local collected = b.place == "collection"
      local e = state.entries[label]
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
  local x, lean = explorers[label], state.bricks[label].lean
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
  local d = explorers[label].proof and state.decisions["proof:" .. label]
  return d and not d.omit and not explorers[label].proof_seen
end

return {
  explorers = explorers,
  collect_explorers = collect_explorers,
  moved_to_explorer = moved_to_explorer,
  copied = copied,
  explorer_block = explorer_block,
  with_explorer = with_explorer,
  explorer_waits = explorer_waits,
}
