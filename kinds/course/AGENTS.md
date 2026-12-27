# Instructions pour les agents

Langue de ce dépôt : français.

Les règles communes aux dépôts de l'auteur sont dans `rules/RULES.md` (sous-module agent-rules) : les lire d'abord. Celles d'ici sont propres à ce dépôt et priment.

## Avant d'écrire

1. Lire `conventions/communes.md`.
2. Lire la page du support travaillé : `conventions/poly.md` et `conventions/exercices.md` pour un chapitre, `conventions/td.md` pour un TD, `conventions/slides.md` pour des transparents, `conventions/tp.md` pour un TP, `conventions/exam.md` pour un examen, `conventions/illustrations.md` pour une figure.
3. Lire `conventions/methode.md` pour une relecture ou une correction.

Le guide de tous les blocs, avec un exemple de chacun, est `tools/docs/writing.md`.

## Règles

- Ne pas modifier le fond mathématique sans l'accord de l'auteur.
- Reprendre les notations et les macros existantes (`content/notations.toml`, `content/macros.tex`).
- Un exercice de TD s'écrit, avec son corrigé, dans un chapitre de `content/` ; le TD l'inclut par `::: {exercise="exo:..."}`.
- Ne jamais éditer un sous-module en place : un changement se fait dans son dépôt, puis une version, puis le pointeur ici.

## Données personnelles

Avant tout commit, vérifier qu'aucune donnée personnelle d'étudiant n'est versionnée : notes, listes nominatives, émargement, rendus nommés, adresses électroniques. Le hook `.githooks/pre-commit` et `./build test` arrêtent les cas courants, pas tous. En cas de doute, ne pas committer et signaler le fichier.

## Vérifications

- `./build test` avant chaque push.
- `./build pdf` et `./build site` quand le texte ou une figure change, et regarder le résultat.
