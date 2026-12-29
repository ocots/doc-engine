-- The titles of the pages, parts and sections, and what the page tells the scripts about them.

local state = require("ocots.state")
local helpers = require("ocots.helpers")

local is_latex, is_html, is_ipynb = state.is_latex, state.is_html, state.is_ipynb
local latexb, html, concat = helpers.latexb, helpers.html, helpers.concat
local inlines_to_latex, impose = helpers.inlines_to_latex, helpers.impose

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
  local r = state.entries[h.identifier]
  if not r then return nil end
  if r.kind == "td" or r.kind == "tp" or r.kind == "exam" then
    if is_latex or is_ipynb then return {} end  -- the title of the document says it
    if state.view == "site" then return page_title(r.name .. " " .. r.number, h) end
    h.content = concat({ pandoc.Str(r.name .. " " .. r.number .. ". ") }, h.content)
    h.classes:insert("unnumbered")
    return h
  end
  if is_latex and state.exam then  -- the parts of an exam, with their total of points
    return latexb("\\begin{docpart}\n" .. inlines_to_latex(h.content) .. "\n\\end{docpart}\\label{"
                  .. h.identifier .. "}")
  end
  if is_latex and (state.view == "td" or state.view == "td-corrige") then
    -- the sections of a tutorial: \\section of the class ocots-td
    return { impose(r), pandoc.Header(1, h.content, h.attr) }
  end
  if r.kind == "part" then
    if is_latex then
      return { impose(r), latexb("\\part{" .. inlines_to_latex(h.content) .. "}\\label{" .. h.identifier .. "}") }
    end
    if state.view == "site" then return page_title(state.part_name .. " " .. r.number, h, " ocots-part") end
    local content = concat({ pandoc.Str(state.part_name .. " " .. r.number .. ". ") }, h.content)
    return pandoc.Header(1, content, { id = h.identifier, class = "ocots-part unnumbered" })
  end
  if is_latex and state.poly_chapters and r.kind == "section" and h.level == 1 then
    return { impose(r), h, latexb("\\minitoc") }
  end
  if is_latex then return { impose(r), h } end
  if r.kind == "subsection" and is_html then return nil end  -- no number there
  if is_ipynb then
    h.content = concat({ pandoc.Str(r.number), pandoc.Space() }, h.content)
    h.classes:insert("unnumbered")
    return h
  end
  -- the title of the page of a chapter (or of a section, in an article): in two steps
  if state.view == "site" and h.level == 1 and not r.number:find(".", 1, true) then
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
    local r = state.entries[f.label]
    if r and f.page and f.title and f.kind ~= "supplement" then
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

-- What the button "Suggest or report" of the page needs: a JSON object that ocots-style
-- (explorer.html) reads, the contract being tests/fixtures/discuss.html there. `discuss` is that of
-- numbering.json (assembler/contribute.py); `items` has the statements, the examples, the figures
-- and the exercises of the page, by key, in no order: the script takes that of the page, and leaves
-- out what the page does not show.
local not_listed = { proof = true, solution = true, prose = true }

local function discuss_data(discuss)
  local items, any = {}, false
  for label, b in pairs(state.bricks) do
    local r, n = state.entries[label], state.td_numbers and state.td_numbers[label]
    if r and not not_listed[b.kind] and (n or b.page == state.recorded_page) then
      local item = { name = r.name .. " " .. (n or r.number) }
      if b.title ~= "" then item.title = b.title end
      if b.lean then
        item.lean = pandoc.List(b.lean.declarations):map(function(d)
          return discuss.source .. d.file .. "#L" .. math.floor(d.first) .. "-L" .. math.floor(d.last)
        end)
      end
      items[label] = item
      any = true
    end
  end
  local data = { version = discuss.version, forms = discuss.forms, search = discuss.search }
  if discuss.address then data.page = discuss.address .. state.current_page end
  if any then data.items = items end
  local json = pandoc.json.encode(data):gsub("</", "<\\/")
  return html('<script type="application/json" id="ocots-discuss">' .. json .. "</script>")
end

return {
  Header = Header,
  langs_beside_title = langs_beside_title,
  page_titles = page_titles,
  tp_pages = tp_pages,
  discuss_data = discuss_data,
}
