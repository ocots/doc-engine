-- The words of the renderings, in the language of the work (numbering.json, "lang",
-- written by the assembler from tools/assembler/assembler/lang.py); English by default.
-- ocots.lua fills this table in place: every module keeps the same one.

return {
  proof = "Proof", short = "Short", full = "Complete", static = "Static",
  interactive = "Interactive",
  ["no-data"] = "No experiment and no data: the figure draws formulas.",
  ["making-of"] = "Behind the scenes", experiment = "Experiment", ["data-title"] = "Data",
  row = "{n} row", rows = "{n} rows", drawing = "Drawing", ["drawing-interactive"] = "Interactive (Observable JS)",
  ["drawing-printed"] = "Printed (pgfplots)", more = "More",
  omitted = "not shown in this view", expand = "Expand all", collapse = "Collapse all",
  ["on-site"] = "This on the site", draft = "Draft:",
  ["draft-text"] = "not in the public edition.", warnings = "Warnings from the assembler:",
  ["all-variants"] = "All variants", references = "References", proofs = "Proofs",
  ["proof-of"] = "Proof of", ["proof-in-appendix"] = "The complete proof is in",
  quiz = "Question", ["quiz-several"] = "Several answers are right.", ["quiz-check"] = "Check",
  ["quiz-show"] = "Show the answer", ["quiz-again"] = "To read again:",
  ["quiz-right"] = "That is right.", ["quiz-wrong"] = "Not that one. Try again, or show the answer.",
  ["quiz-partly"] = "Not yet: the choices ticked are not exactly the right ones.",
  ["quiz-answers"] = "Answers to the questions", ["quiz-page"] = "page",
  appendix = "Appendix", outline = "Outline", skills = "What you should be able to do",
  idea = "Idea of the proof", flash = "Quick question", bonus = "Bonus", answer = "Answer:",
  ["proof-in-poly"] = "See the lecture notes.", ["special-case"] = "special case of",
}
