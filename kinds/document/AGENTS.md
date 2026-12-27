# Instructions pour les agents

Langue de ce dépôt : français.

Les règles communes aux dépôts de l'auteur sont dans `rules/RULES.md` (sous-module agent-rules) : les lire d'abord. Celles d'ici sont propres à ce dépôt et priment.

## Avant d'écrire

1. Lire `rules/writing.md`, puis `rules/writing-working-document.md` : ce document est un document de travail.
2. Lire `conventions/RULES.md` : les versions, la relecture, la déclaration sur l'IA, la publication.

Le guide de tous les blocs, avec un exemple de chacun, est `tools/docs/writing.md`.

## Règles

- Ne pas modifier le fond mathématique sans l'accord de l'auteur.
- Reprendre les notations et les macros existantes (`content/notations.toml`, `content/macros.tex`).
- Dire de chaque résultat s'il est connu (avec sa référence), adapté, nouveau ou ouvert.
- Seul l'auteur marque une section comme relue, choisit un numéro de version et publie.
- Ne jamais éditer un sous-module en place : un changement se fait dans son dépôt, puis une version, puis le pointeur ici.

## Données personnelles

Avant tout commit, vérifier qu'aucune donnée personnelle n'est versionnée : listes nominatives, réponses de participants, adresses électroniques. Le hook `.githooks/pre-commit` et `./build test` arrêtent les cas courants, pas tous. En cas de doute, ne pas committer et signaler le fichier.

## Vérifications

- `./build test` avant chaque push.
- `./build pdf` et `./build site` quand le texte ou une figure change, et regarder le résultat.
