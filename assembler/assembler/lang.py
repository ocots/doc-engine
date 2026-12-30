"""The words of the renderings, per language (content/metadata.toml: language = "en" | "fr").

NAMES are the names of the numbered objects (used in references: "Theorem 1.2"); STRINGS
are the words of the site and the PDF that the Lua filter writes (buttons, tabs, notes).
Both are written to numbering.json ("lang"), so that the filter decides nothing.
"""

from __future__ import annotations

NAMES = {
    "en": {
        "definition": "Definition", "theorem": "Theorem", "proposition": "Proposition",
        "corollary": "Corollary", "lemma": "Lemma", "remark": "Remark", "example": "Example",
        "assumption": "Assumption",
        "figure": "Figure", "part": "Part", "section": "Section", "chapter": "Chapter",
        "exercise": "Exercise", "td": "Tutorial", "tp": "Practical",
        "exam": "Exam",
    },
    "fr": {
        "definition": "Définition", "theorem": "Théorème", "proposition": "Proposition",
        "corollary": "Corollaire", "lemma": "Lemme", "remark": "Remarque", "example": "Exemple",
        "assumption": "Hypothèse",
        "figure": "Figure", "part": "Partie", "section": "Section", "chapter": "Chapitre",
        "exercise": "Exercice", "td": "TD", "tp": "TP", "exam": "Examen",
    },
}

STRINGS = {
    "en": {
        "proof": "Proof", "short": "Short", "full": "Complete",
        "static": "Static", "interactive": "Interactive",
        "no-data": "No experiment and no data: the figure draws formulas.", "more": "More",
        "making-of": "Behind the scenes", "experiment": "Experiment", "data-title": "Data",
        "row": "{n} row", "rows": "{n} rows", "drawing": "Drawing",
        "drawing-interactive": "Interactive (Observable JS)",
        "drawing-printed": "Printed (pgfplots)",
        "omitted": "not shown in this view", "expand": "Expand all", "collapse": "Collapse all",
        "on-site": "This on the site",
        "draft": "Draft:", "draft-text": "not in the public edition.",
        "warnings": "Warnings from the assembler:", "all-variants": "All variants",
        "contents": "Table of contents", "references": "Bibliography", "index": "Index", "symbols": "Symbols", "proofs": "Proofs", "proof-of": "Proof of",
        "proof-in-appendix": "The complete proof is in", "appendix": "Appendix",
        "pdf": "PDF", "slides": "Slides", "solution": "Solution",
        "statement-pdf": "Statement", "solution-pdf": "Solutions", "tds": "Tutorials",
        "tps": "Practical works", "notebook": "Notebook", "archive": "Archive (notebook and files)",
        "copy": "Copy", "binder": "Open in Binder", "colab": "Open in Colab",
        "journal": "Changelog", "review": "review",
        "home": "Home", "course": "Course", "resources": "Resources",
        "menu-reference": "Reference", "menu-about": "About",
        "about": "How this course is made",
        "poly": "Lecture notes (PDF)", "poly-page": "Lecture notes, p. {page}",
        "poly-page-pdf": "Lecture notes, p. {page} ({pdf} in the PDF)",
        "objectives": "Objectives", "further": "Going further",
        "of-course": "of the lecture notes",
        "supplement": "Supplement", "supplement-pdf": "Supplement (PDF)",
        "of-supplement": "of the Supplement", "quoted": "“{title}”",
        "outline": "Outline", "skills": "What you should be able to do",
        "idea": "Idea of the proof", "flash": "Quick question", "bonus": "Bonus",
        "answer": "Answer:",
        "quiz": "Question", "quiz-several": "Several answers are right.",
        "quiz-check": "Check", "quiz-show": "Show the answer", "quiz-again": "To read again:",
        "quiz-right": "That is right.", "quiz-wrong": "Not that one. Try again, or show the answer.",
        "quiz-partly": "Not yet: the choices ticked are not exactly the right ones.",
        "quiz-answers": "Answers to the questions", "quiz-page": "page",
        "proof-in-poly": "See the lecture notes.", "special-case": "special case of",
        "search-alias": "{name} {title}",
        "solutions": "Solutions to the exercises",
        "activities": "Activities",
        "activities-intro": "The course can be read without them. They are there to try out a definition, to take up a challenge, to check what you have understood.",
        "activity-note": "On the site:", "activity-manipulate": "Manipulate", "activity-play": "Play", "activity-quiz": "Quiz",
        "notations": "Notations",
        "notations-intro": "The notation below is fixed for the whole text: the same object keeps the same name throughout.",
        "untranslated-part": "Not translated yet: this part is given in its original language.",
        "untranslated": "This page is not translated yet: it is shown in its original language.",
        "start": "Start the course", "lecture-notes": "Lecture notes",
        "slides-in-pdf": "The slides in PDF:",
        "elsewhere-chapter": "This chapter elsewhere", "elsewhere-section": "This section elsewhere",
        "exams": "Exams", "elsewhere-exam": "This exam elsewhere", "paper-pdf": "Paper",
        "duration": "Duration", "documents": "Documents", "calculator": "Calculator",
        "marks": "Marks", "colon": ":", "point": "point", "points": "points", "decimal": ".",
        "elsewhere-td": "This tutorial elsewhere", "elsewhere-tp": "This practical work elsewhere",
        "tp-in": "Do this practical work in {language}",
        # Lean; Markdown, for the site and the PDF
        "explorer": "Explore", "explorer-statement": "Statement",
        "models": "Models", "counter-models": "Counter-models", "model": "Model",
        "counter-model": "Counter-model, without “{hypothesis}”",
        "without": "without “{hypothesis}”",
        "in-explorer": "Shown in “{explorer}”: {statement}.",
        "lean-badge": "Formalised in Lean",
        "lean-badge-note": "Formalised in Lean, with the differences given in “Explore”",
        "lean-difference": "How the formal statement differs.",
        "lean-lines": "{file}, lines {first}–{last}",
        "lean-checked": "Checked at this build: no `sorry`, no axiom other than {axioms}; "
                        "Lean {lean}, Mathlib {mathlib}.",
        "lean-review": "declarations checked: {n}", "lean-review-note": "with a note",
        "lean-appendix": "Formalisation in Lean",
        "lean-page": "Formalisation",
        "lean-page-intro": "The statements below are formalised in Lean: each has a formal version, "
                           "whose proof was checked by Lean {lean} with Mathlib {mathlib} when "
                           "this site was built. No proof is left unfinished, and the only axioms "
                           "are those of Lean: {axioms}.",
        "lean-page-count": "Statements formalised: {n} of {total}.",
        "lean-page-statement": "Statement", "lean-page-lean": "Lean", "lean-page-state": "State",
        "lean-page-same": "Checked", "lean-page-note": "Checked, with a difference",
        "lean-page-none": "Not formalised",
        "lean-page-of": "{role}: {statement}",
        "lean-page-hypotheses": "For each hypothesis, the counter-model that shows that it cannot be removed.",
        "lean-page-hypothesis": "Hypothesis", "lean-page-counter-model": "Counter-model",
        "lean-intro": "The statements below are formalised in Lean ({lean}) with Mathlib "
                      "({mathlib}), in the directory {directory} of the repository of this "
                      "text; they are marked{mark} in the text. At the build of this document, "
                      "each declaration was checked: it exists, contains no `sorry` and depends "
                      "on no axiom other than {axioms}. When the formal statement differs from "
                      "that of the text, the difference is given.",
    },
    "fr": {
        "proof": "Démonstration", "short": "Courte", "full": "Complète",
        "static": "Statique", "interactive": "Interactive",
        "no-data": "Ni expérience ni données : la figure trace des formules.", "more": "Plus",
        "making-of": "Coulisses", "experiment": "Expérience", "data-title": "Données",
        "row": "{n} ligne", "rows": "{n} lignes", "drawing": "Tracé",
        "drawing-interactive": "Interactive (Observable JS)",
        "drawing-printed": "Imprimée (pgfplots)",
        "omitted": "absent de cette vue", "expand": "Tout déplier", "collapse": "Tout replier",
        "on-site": "Ceci sur le site",
        "draft": "Brouillon :", "draft-text": "absent de l'édition publique.",
        "warnings": "Avertissements de l'assembleur :", "all-variants": "Toutes les variantes",
        "contents": "Table des matières", "references": "Bibliographie", "index": "Index des notions",
        "symbols": "Symboles", "proofs": "Démonstrations", "proof-of": "Démonstration de",
        "proof-in-appendix": "La preuve complète est en", "appendix": "annexe",
        "pdf": "PDF", "slides": "Transparents", "solution": "Corrigé",
        "statement-pdf": "Énoncé", "solution-pdf": "Corrigé", "tds": "Travaux dirigés",
        "tps": "Travaux pratiques", "notebook": "Notebook",
        "archive": "Archive (notebook et fichiers)", "copy": "Copier",
        "binder": "Ouvrir dans Binder", "colab": "Ouvrir dans Colab",
        "journal": "Journal des versions", "review": "relecture",
        "home": "Accueil", "course": "Cours", "resources": "Ressources",
        "menu-reference": "Repères", "menu-about": "À propos",
        "about": "Comment ce cours est fait",
        "poly": "Polycopié (PDF)", "poly-page": "Polycopié, p. {page}",
        "poly-page-pdf": "Polycopié, p. {page} ({pdf} du PDF)",
        "objectives": "Objectifs", "further": "Pour aller plus loin",
        "of-course": "du poly",
        "supplement": "Compléments", "supplement-pdf": "Compléments (PDF)",
        "of-supplement": "des Compléments", "quoted": "«\u00a0{title}\u00a0»",
        "outline": "Plan", "skills": "À savoir faire",
        "idea": "Idée de la preuve", "flash": "Question éclair", "bonus": "Bonus",
        "answer": "Réponse :",
        "quiz": "Question", "quiz-several": "Plusieurs réponses sont justes.",
        "quiz-check": "Vérifier", "quiz-show": "Voir la réponse", "quiz-again": "À relire :",
        "quiz-right": "C’est juste.",
        "quiz-wrong": "Ce n’est pas cette réponse. On peut réessayer, ou voir la réponse.",
        "quiz-partly": "Pas encore : les choix cochés ne sont pas exactement les bons.",
        "quiz-answers": "Réponses aux questions", "quiz-page": "page",
        "proof-in-poly": "Voir le polycopié.", "special-case": "cas particulier :",
        "search-alias": "{name} de {title}",
        "solutions": "Corrigés des exercices",
        "activities": "Activités",
        "activities-intro": "Le cours se lit sans elles. Elles servent à manipuler une définition, à se mettre au défi, à vérifier qu’on a compris.",
        "activity-note": "Sur le site :", "activity-manipulate": "Manipuler", "activity-play": "Jouer", "activity-quiz": "Se tester",
        "notations": "Notations",
        "notations-intro": "Les notations ci-dessous sont fixées pour tout le cours : un même objet garde le même nom dans tout le texte.",
        "untranslated-part": "Pas encore traduit : cette partie est donnée dans sa langue "
                             "d'origine.",
        "untranslated": "Cette page n'est pas encore traduite : elle est donnée dans sa langue "
                        "d'origine.",
        "start": "Commencer le cours", "lecture-notes": "Polycopié",
        "slides-in-pdf": "Les transparents en PDF :",
        "elsewhere-chapter": "Ce chapitre ailleurs", "elsewhere-section": "Cette section ailleurs",
        "exams": "Examens", "elsewhere-exam": "Cet examen ailleurs", "paper-pdf": "Sujet",
        "duration": "Durée", "documents": "Documents", "calculator": "Calculatrice",
        "marks": "Barème", "colon": "\u00a0:", "point": "point", "points": "points", "decimal": ",",
        "elsewhere-td": "Ce TD ailleurs", "elsewhere-tp": "Ce TP ailleurs",
        "tp-in": "Faire ce TP en {language}",
        "explorer": "Explorer", "explorer-statement": "Énoncé",
        "models": "Modèles", "counter-models": "Contre-modèles", "model": "Modèle",
        "counter-model": "Contre-modèle, sans « {hypothesis} »",
        "without": "sans « {hypothesis} »",
        "in-explorer": "Montré dans « {explorer} » : {statement}.",
        "lean-badge": "Formalisé en Lean",
        "lean-badge-note": "Formalisé en Lean, avec les différences données dans « Explorer »",
        "lean-difference": "Ce qui change dans l'énoncé formel.",
        "lean-lines": "{file}, lignes {first} à {last}",
        "lean-checked": "Vérifié à cette compilation : aucun `sorry`, aucun axiome autre que "
                        "{axioms} ; Lean {lean}, Mathlib {mathlib}.",
        "lean-review": "déclarations vérifiées : {n}", "lean-review-note": "avec une note",
        "lean-appendix": "Formalisation en Lean",
        "lean-page": "Formalisation",
        "lean-page-intro": "Les énoncés ci-dessous sont formalisés en Lean : chacun a une version "
                           "formelle, dont la preuve a été vérifiée par Lean {lean} avec Mathlib "
                           "{mathlib} à la construction de ce site. Aucune preuve n'est laissée "
                           "inachevée, et les seuls axiomes sont ceux de Lean : {axioms}.",
        "lean-page-count": "Énoncés formalisés : {n} sur {total}.",
        "lean-page-statement": "Énoncé", "lean-page-lean": "Lean", "lean-page-state": "État",
        "lean-page-same": "Vérifié", "lean-page-note": "Vérifié, avec une différence",
        "lean-page-none": "Pas formalisé",
        "lean-page-of": "{role} : {statement}",
        "lean-page-hypotheses": "Pour chaque hypothèse, le contre-modèle qui montre qu'elle ne se retire pas.",
        "lean-page-hypothesis": "Hypothèse", "lean-page-counter-model": "Contre-modèle",
        "lean-intro": "Les énoncés ci-dessous sont formalisés en Lean ({lean}) avec Mathlib "
                      "({mathlib}), dans le dossier {directory} du dépôt de ce texte ; ils sont "
                      "marqués{mark} dans le texte. À la compilation de ce document, chaque "
                      "déclaration a été vérifiée : elle existe, ne contient aucun `sorry` et ne "
                      "dépend d'aucun axiome autre que {axioms}. Quand l'énoncé formel diffère de "
                      "celui du texte, la différence est donnée.",
    },
}


# What the work is (metadata.toml: kind). A document that is not a course, such as a survey or
# a working paper, has these words instead of those of a course.
KINDS = ("course", "document")
DOCUMENT = {
    "en": {
        "course": "Text", "start": "Start reading", "lecture-notes": "PDF",
        "about": "How this document is made",
        "poly": "The document (PDF)", "poly-page": "PDF, p. {page}",
        "poly-page-pdf": "PDF, p. {page} ({pdf} in the file)",
        "of-course": "of the document", "proof-in-poly": "See the document.",
        "activities-intro": "The text can be read without them. They are there to try out a definition, to take up a challenge, to check what you have understood.",
    },
    "fr": {
        "course": "Texte", "start": "Commencer la lecture", "lecture-notes": "PDF",
        "about": "Comment ce document est fait",
        "poly": "Le document (PDF)", "poly-page": "PDF, p. {page}",
        "poly-page-pdf": "PDF, p. {page} ({pdf} du fichier)",
        "of-course": "du document", "proof-in-poly": "Voir le document.",
        "activities-intro": "Le texte se lit sans elles. Elles servent à manipuler une définition, à se mettre au défi, à vérifier qu’on a compris.",
        "notations-intro": "Les notations ci-dessous sont fixées pour tout le document : un même objet garde le même nom dans tout le texte.",
    },
}


# The name of each language in itself: the link to the other languages of the site.
NATIVE = {"en": "English", "fr": "Français"}


def words(language: str, kind: str = "course") -> dict:
    """The names and strings of a language, for a course or another document (KINDS); an
    unknown language is an error."""
    if language not in NAMES:
        raise ValueError(f"content/metadata.toml: language '{language}' is not one of "
                         + ", ".join(sorted(NAMES)))
    strings = STRINGS[language] | (DOCUMENT[language] if kind == "document" else {})
    return {"language": language, "names": NAMES[language], "strings": strings}
