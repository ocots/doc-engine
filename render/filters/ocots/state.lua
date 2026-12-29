-- What the parts of the filter share about the document being rendered. ocots.lua fills it from
-- the files of the assembler and the metadata; some parts add to it while they render.
-- Always read a field as state.<field>: a local copy made when a module is loaded would keep the
-- value of before the document. Only the three formats, known from the start, may be copied.

return {
  is_latex = quarto.doc.is_format("latex"),
  is_html = quarto.doc.is_format("html"),
  -- the notebook of a practical work: its cells must stay at the top level
  is_ipynb = quarto.doc.is_format("ipynb"),

  -- numbering.json
  entries = {},
  bricks = {},
  lean_setting = nil,
  citations = {},              -- key of a reference -> its number in the course
  activities = pandoc.List(),  -- the activities of this language
  course_files = {},           -- the files of the course, to which a tutorial says "of the lecture notes"
  part_name = "Part",
  supplement = nil,            -- the PDF of the supplement: its page, and the address of the site
  in_supplement = false,       -- this document is that PDF

  -- the view and the page
  view = "",
  current_page = "",
  french = false,              -- the language of the document (metadata lang)
  -- The same page as numbering.json names it: a practical work has one page per programming
  -- language, and its objects are recorded on the page of the first one.
  recorded_page = "",
  decisions = {},
  slide_decisions = nil,       -- view-slides.json, for the cross-references of the slides
  lean_print = "none",         -- what a PDF shows of Lean: "none" | "mark" | "appendix"
  review = nil,                -- review.json, in the review build of the site
  interactive = {},            -- label -> blocks of the compiled Observable JS cells
  notebook_macros = nil,       -- the macros a notebook expands: name -> { n = arguments, body = text }

  -- the document
  doc_files = nil,             -- the content files of this PDF (metadata ocots-files): set of names
  -- In a tutorial (its PDFs, its page): the exercises it includes from the course, with their
  -- number in the tutorial (numbering.json, the file of the tutorial: "exercises").
  td_numbers = nil,
  td_solutions = false,        -- does this edition give the solutions of the tutorial?
  exam = nil,                  -- an exam (its page, its PDFs): its file in numbering.json
  tp_document = false,         -- a practical work (its page, its notebooks)
  -- The poly (a PDF that is not a tutorial): the solution of an exercise goes into its box,
  -- after \solution, and the template (solutions=end) prints them all at the end.
  in_poly = false,
  poly_chapters = false,       -- the poly is divided in chapters: a table of contents under each

  -- what the rendering leaves for the end of a PDF
  appendix = pandoc.List(),       -- proofs sent to the appendix
  lean_appendix = pandoc.List(),  -- statements linked to Lean, in order
  figures_alone = {},             -- the figures alone on their slide, in PDF: set of labels
  figure_heights = {},            -- the height asked for on the slides (height=): label -> percent
  exam_note = nil,                -- the note of the instructions of an exam, for the head of its PDF
  solutions_printed = false,
  index_used = false,             -- at least one .idx/.idxdef entry in the poly
}
