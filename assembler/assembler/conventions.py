"""Les règles des conventions de rédaction (ocourses/conventions) vérifiées sur l'arbre.

Le pilote de ocourses/.github#2 (étape 4) : les règles qu'ocots-lint vérifiait sur le
LaTeX, vérifiées ici sur les briques, sans expressions régulières sur le texte.

  P2  enchaînement de boîtes sans texte entre elles (une preuve ou un corrigé suit sa
      boîte : il ne compte pas) ; deux exceptions : une série d'exercices, et l'entrée
      dans une remarque (ce qui en sort reste soumis à la règle)
  P5  plus de trois remarques d'affilée : le contenu a quitté le fil

Une exemption se pose avant les blocs concernés, avec sa raison :
    <!-- ocots-lint: ignore P5 — quatre remarques indépendantes et optionnelles -->

Ce sont des avertissements : la version de relecture les montre sur la page concernée.
"""

from __future__ import annotations

from .tree import Brick, Tree, Warning_

BOXES = {"definition", "theorem", "proposition", "corollary", "lemma", "remark", "example",
         "exercise"}
ATTACHED = {"proof", "solution"}


def check(tree: Tree) -> list[str]:
    bricks: dict[str, Brick] = {b.label: b for b in tree.bricks}
    page = {f["file"]: f.get("page") for f in tree.files}
    warnings: list[str] = []
    for file, flow in tree.flow.items():
        ignored: set[str] = set()
        previous: Brick | None = None   # the last box, with no text since
        remarks: list[str] = []
        for kind, value in flow:
            if kind == "ignore":
                ignored.add(value.split()[0])
                continue
            if kind != "brick":  # text or header: the thread goes on
                previous = None
                _remarks(remarks, ignored, file, page, warnings)
                remarks, ignored = [], set()
                continue
            b = bricks.get(value)
            if b is None or b.kind in ATTACHED:
                continue
            if b.kind not in BOXES:  # a figure, a paragraph of prose: part of the thread
                previous = None
                continue
            exception = (b.kind == "remark"
                         or (previous is not None and previous.kind == b.kind == "exercise"))
            if previous is not None and not exception and "P2" not in ignored:
                warnings.append(Warning_(f"P2 — {previous.label} puis {b.label} : deux boîtes "
                                         "sans texte entre elles (conventions, P2)",
                                         page.get(file)))
            previous = b
            if b.kind == "remark":
                remarks.append(b.label)
            else:
                _remarks(remarks, ignored, file, page, warnings)
                remarks = []
        _remarks(remarks, ignored, file, page, warnings)
    return warnings


def _remarks(remarks, ignored, file, page, warnings):
    if len(remarks) > 3 and "P5" not in ignored:
        warnings.append(Warning_(f"P5 — {len(remarks)} remarques d'affilée ({remarks[0]} à "
                                 f"{remarks[-1]}) : le contenu a quitté le fil (conventions, P5)",
                                 page.get(file)))
