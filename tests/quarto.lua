-- Une fausse table `quarto` pour les tests du filtre (tools/tests/test_filtre.py) : le
-- filtre n'en utilise que quarto.doc.is_format, que l'on déduit du format de pandoc, et
-- quarto.doc.include_text.
local formats = {
  latex = { latex = true, beamer = true },
  html = { html = true, html5 = true, revealjs = true },
  ipynb = { ipynb = true },
}
-- quarto.doc.include_text écrit dans le fichier OCOTS_INCLUDES : « où », puis le texte.
quarto = { doc = {
  is_format = function(name)
    return formats[name] ~= nil and formats[name][FORMAT] == true
  end,
  include_text = function(where, text)
    local f = assert(io.open(assert(os.getenv("OCOTS_INCLUDES")), "a"))
    f:write(where, "\n", text, "\n")
    f:close()
  end,
} }
-- Quarto looks for the modules of a filter beside it (ocots/*.lua); pandoc alone does not.
local filter = os.getenv("OCOTS_FILTER")
package.path = filter:match("^(.*)/") .. "/?.lua;" .. package.path
return dofile(filter)
