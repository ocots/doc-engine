-- The entries of the bibliography. Citeproc gives each one in three parts, in the order of the PDF
-- (assembler/numeric.csl): the authors, the title (the only csl-indent), the rest, with its DOI or
-- its address. The site has them on three lines, the title first and leading to the same address;
-- the PDF has them one after the other, separated by commas.

-- The address of an entry: the last link of its last part.
local function address(details)
  local target = nil
  pandoc.Span(details):walk({ Link = function(l) target = l.target end })
  return target
end

local function parts_of(entry)
  local parts = { authors = nil, title = nil, details = nil }
  for _, x in ipairs(entry.content) do
    if x.t == "Span" and x.classes:includes("csl-indent") then
      parts.title = x.content
    elseif x.t == "Span" and x.classes:includes("csl-block") then
      parts[(parts.title or parts.authors) and "details" or "authors"] = x.content
    end
  end
  return parts
end

local function on_site(parts)
  local out = pandoc.List()
  local target = parts.details and address(parts.details)
  if target and parts.title then parts.title = { pandoc.Link(parts.title, target) } end
  for _, name in ipairs({ "title", "authors", "details" }) do
    if parts[name] then
      -- the line breaks are in the text, not only in the style: a copy keeps them
      if #out > 0 then out:insert(pandoc.LineBreak()) end
      out:insert(pandoc.Span(parts[name], { class = "ocots-bib-" .. name }))
    end
  end
  return out
end

local function in_pdf(parts)
  local out = pandoc.List()
  for _, name in ipairs({ "authors", "title", "details" }) do
    if parts[name] then
      if #out > 0 then out:extend({ pandoc.Str(","), pandoc.Space() }) end
      out:extend(parts[name])
    end
  end
  out:insert(pandoc.Str("."))
  return out
end

local function layout(references, site)
  return references:walk({
    Span = function(s)
      if not s.classes:includes("csl-right-inline") then return nil end
      s.content = (site and on_site or in_pdf)(parts_of(s))
      return s
    end,
  })
end

return { layout = layout }
