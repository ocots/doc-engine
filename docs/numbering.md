# Le format de `numbering.json`

`numbering.json` est ce que l'assembleur transmet au reste du moteur : les numéros, les blocs et
les fichiers du cours, calculés une fois. Il est écrit dans
`out/internal/assembly/<édition>/<langue>/` par `tools/assembler/assembler/outputs.py`
(`write_assembly`), et lu par :

| Lecteur | Ce qu'il en fait |
|---|---|
| `render/filters/ocots.lua` et ses modules (`render/filters/ocots/`) | le rendu de chaque page et de chaque document |
| `tools/check_numbering.py` | compare les numéros imprimés dans le PDF à `entries` |
| `tools/search_index.py` | ajoute les énoncés et l'index à la recherche du site |
| `tools/build.py` | sait quelle page refaire quand une figure change |
| `tools/publish.py` | vérifie qu'un corrigé non publié ne sort pas |

Un exemple complet est dans
[`tools/tests/contract/numbering.json`](../tools/tests/contract/numbering.json). Le test
`tools/tests/test_contrat.py` vérifie que l'assembleur le produit, que chaque lecteur le lit, sauf
`publish.py` qui a ses propres tests, et que les tableaux ci-dessous donnent exactement ses champs.

Notation : `*` remplace une clé qui est une donnée (un label), `[]` un élément de liste. Un champ
« facultatif » est absent quand il ne s'applique pas ; il n'est jamais `null`, qui serait vrai en
Lua.

## `entries` : ce qui a un label

La clé est le label. C'est ce qu'un renvoi `@thm:principal` trouve.

| Champ | Type | Sens |
|---|---|---|
| `entries` | objet | un élément par titre, énoncé, figure, équation étiquetée ou bloc de prose |
| `entries.*.label` | texte | le label, répété |
| `entries.*.kind` | texte | `part`, `section` (un chapitre aussi), `subsection` (un titre `###` qui a un label), `td`, `tp`, `exam`, `equation`, `prose`, ou le genre du bloc |
| `entries.*.name` | texte | le nom dans la langue du cours (« Théorème ») ; vide pour une équation ou de la prose |
| `entries.*.number` | texte | le numéro imprimé (« 1.1.2 », « I ») ; vide pour de la prose |
| `entries.*.counter` | texte, facultatif | le compteur LaTeX que le filtre impose ; absent d'un TD, d'un TP, d'un examen et de la prose |
| `entries.*.value` | entier, facultatif | la valeur de ce compteur |
| `entries.*.page` | texte | la page du site (`chap-un.html`), ou le PDF des Compléments (`complements.pdf`), qui n'ont pas de page |
| `entries.*.file` | texte | le fichier source, relatif à `content/` |
| `entries.*.title` | texte, facultatif | pour une sous-section, son titre : le site n'affiche pas son numéro, un renvoi y dit son titre |

## `bricks` : les blocs

La clé est le label ; `proof:<label>` pour une preuve, `solution:<label>` pour un corrigé.

| Champ | Type | Sens |
|---|---|---|
| `bricks` | objet | un élément par bloc de l'édition ; un corrigé non publié en est absent |
| `bricks.*.kind` | texte | `definition`, `theorem`, `proposition`, `corollary`, `lemma`, `assumption`, `remark`, `example`, `figure`, `exercise`, `proof`, `solution`, `prose` |
| `bricks.*.variants` | liste | ses variantes, dans l'ordre (`short`, `full`), y compris pour un corrigé dont une réponse a une version courte ; pour une figure, `static` et `interactive` |
| `bricks.*.page` | texte | sa page du site |
| `bricks.*.title` | texte | son titre, en texte ; vide sans titre |
| `bricks.*.target` | texte, facultatif | pour une preuve ou un corrigé, le label de ce à quoi il répond |
| `bricks.*.figure` | objet, facultatif | les fichiers d'une figure, relatifs à la racine du dépôt |
| `bricks.*.figure.tex` | texte | son tracé imprimé |
| `bricks.*.figure.ojs` | texte, facultatif | son tracé interactif |
| `bricks.*.figure.data` | liste | les données qu'elle lit ; vide si elle trace des formules |
| `bricks.*.figure.scripts` | liste | les scripts qui les ont produites |
| `bricks.*.hypotheses` | objet, facultatif | nom d'une hypothèse de l'énoncé -> ses mots (`.hyp`, `assembler/models.py`) |
| `bricks.*.of` | texte, facultatif | pour un exemple, l'énoncé dont il est un modèle ou un contre-modèle |
| `bricks.*.drops` | texte, facultatif | pour un contre-modèle, l'hypothèse qu'il ne vérifie pas |
| `bricks.*.place` | texte, facultatif | avec `of` : `prose`, ou `collection` (sans numéro ni élément dans `entries`) |
| `bricks.*.lean` | objet, facultatif | les déclarations Lean d'un énoncé (`assembler/lean.py`) |
| `bricks.*.lean.note` | booléen | l'énoncé a une `lean-note` |
| `bricks.*.lean.declarations` | liste | une déclaration par nom donné dans `lean="..."` |
| `bricks.*.lean.declarations[].name` | texte | son nom complet |
| `bricks.*.lean.declarations[].kind` | texte | `theorem`, `def`… |
| `bricks.*.lean.declarations[].module` | texte | son module |
| `bricks.*.lean.declarations[].file` | texte | son fichier, relatif à la racine du dépôt |
| `bricks.*.lean.declarations[].first` | entier | sa première ligne |
| `bricks.*.lean.declarations[].last` | entier | sa dernière ligne |
| `bricks.*.lean.declarations[].axioms` | liste | les axiomes dont elle dépend |
| `bricks.*.lean.declarations[].code` | texte | son code |
| `bricks.*.lean.declarations[].statement` | texte, facultatif | pour un théorème, son énoncé (le code jusqu'au `:=`) |
| `bricks.*.lean.declarations[].proof` | texte, facultatif | pour un théorème, sa preuve (la suite du code) |

## `files` : les fichiers du cours

Dans l'ordre du cours : les parties et leurs chapitres, puis les chapitres des Compléments, les TD, les TP et les examens.

| Champ | Type | Sens |
|---|---|---|
| `files` | liste | un élément par fichier de `content/structure.toml` présent dans l'édition |
| `files[].file` | texte | le fichier, relatif à `content/` |
| `files[].label` | texte | son label dans `structure.toml` (`id`) |
| `files[].kind` | texte | `part`, `section`, `supplement`, `td`, `tp` ou `exam` |
| `files[].status` | texte | `published` ou `draft` |
| `files[].title` | texte | son titre |
| `files[].short` | texte | son titre court, pour le menu ; vide sans titre court |
| `files[].number` | texte, facultatif | son numéro ; pour un examen, « 2026-2027, session 1 » ; absent d'une partie (voir `entries`) |
| `files[].page` | texte | sa page du site ; pour un TP, celle du premier langage ; pour un chapitre des Compléments, leur PDF |
| `files[].solutions` | texte | `published` ou `draft`, comme dans `structure.toml` |
| `files[].with_solutions` | booléen | cette édition a ses corrigés |
| `files[].slides` | texte, facultatif | les transparents écrits pour ce chapitre |
| `files[].slides-bricks` | liste, facultatif | les blocs que ces transparents incluent |
| `files[].exercises` | objet, facultatif | TD seulement : label d'un exercice inclus -> son numéro dans le TD |
| `files[].year` | texte, facultatif | examen seulement : son année universitaire |
| `files[].session` | texte, facultatif | examen seulement : sa session |
| `files[].points` | entier, facultatif | examen seulement : le total de ses points ; 0 sans barème |
| `files[].instructions` | objet, facultatif | examen seulement : ce que dit son en-tête (`assembler/exams.py`) |
| `files[].instructions.duration` | texte | sa durée |
| `files[].instructions.documents` | texte | les documents autorisés |
| `files[].instructions.calculator` | texte | la calculatrice, autorisée ou non |
| `files[].programming-languages` | liste, facultatif | TP seulement : ses langages |
| `files[].programming-pages` | objet, facultatif | TP seulement : langage -> page |
| `files[].translation-of` | texte, facultatif | dans une traduction : le fichier d'origine |
| `files[].slides-of` | texte, facultatif | dans une traduction : les transparents d'origine |
| `files[].untranslated` | booléen, facultatif | dans une traduction : pas encore traduit, donné dans sa langue |

## `lang` : la langue

| Champ | Type | Sens |
|---|---|---|
| `lang` | objet | les mots du rendu, de `assembler/lang.py` : le filtre n'en choisit aucun |
| `lang.language` | texte | `fr` ou `en` |
| `lang.names` | objet | genre d'objet -> son nom |
| `lang.strings` | objet | clé -> mot du site ou du PDF |
| `lang.alternates` | liste | les autres langues du site ; vide sans traduction |
| `lang.alternates[].language` | texte | son code |
| `lang.alternates[].name` | texte | son nom, dans cette langue |
| `lang.alternates[].prefix` | texte | le chemin d'une page vers la même page dans cette langue |
| `lang.alternates[].missing` | liste, facultatif | les pages que cette langue n'a pas : le lien mène à son accueil |

## `lean`, `discuss`, `index`, `citations`, `activities` : facultatifs

| Champ | Type | Sens |
|---|---|---|
| `lean` | objet, facultatif | présent si un énoncé est relié à Lean |
| `lean.toolchain` | texte | la version de Lean |
| `lean.mathlib` | texte | celle de Mathlib |
| `lean.axioms` | liste | les axiomes admis |
| `discuss` | objet, facultatif | ce qu'il faut au bouton « Proposer ou signaler » (`assembler/contribute.py`) ; présent si `metadata.toml` a `repository` |
| `discuss.version` | texte | la version, telle qu'elle s'écrit dans une issue |
| `discuss.source` | texte | le début de l'adresse d'un fichier du dépôt public |
| `discuss.search` | texte | le début de l'adresse d'une recherche dans ses issues |
| `discuss.forms` | objet | les adresses des formulaires |
| `discuss.forms.error` | texte | celui d'une erreur |
| `discuss.forms.question` | texte | celui d'une question ou d'une idée |
| `discuss.address` | texte, facultatif | le début de l'adresse d'une page du site dans cette langue ; absent si `metadata.toml` n'a pas `site` |
| `index` | liste, facultatif | les marques de l'index que le site montre (`assembler/resources.py`) |
| `index[].entry` | texte | l'entrée, sous-entrée comprise (« Limite, unicité ») |
| `index[].href` | texte | la page et l'ancre : l'énoncé qui contient la marque, sinon la marque elle-même |
| `index[].place` | texte | où elle est (« Théorème 1.1.2 ») |
| `index[].definition` | booléen | la notion y est définie |
| `index[].words` | liste | d'autres mots pour la recherche : les synonymes et les clés de tri |
| `supplement` | objet, facultatif | présent si le cours a des Compléments, un second PDF |
| `supplement.page` | texte | ce PDF (`complements.pdf`) |
| `supplement.site` | texte, facultatif | l'adresse du site dans cette langue : un renvoi d'un PDF à l'autre passe par lui ; absent si `metadata.toml` n'a pas `site` |
| `citations` | objet, facultatif | clé d'une référence citée -> son numéro ; le texte des références est dans `references.json` |
| `activities` | liste, facultatif | les activités qui ont un titre dans cette langue (`assembler/activities.py`) |
| `activities[].name` | texte | son nom, celui de ses fichiers |
| `activities[].about` | texte | le label de l'énoncé qu'elle fait travailler |
| `activities[].type` | texte | `manipulate`, `play` ou `quiz` |
| `activities[].minutes` | entier | sa durée |
| `activities[].title` | texte | son titre |
| `activities[].summary` | texte | son résumé |
| `activities[].page` | texte | sa page du site |
| `activities[].image` | texte | sa vignette |
| `activities[].short` | texte, facultatif | son adresse courte : `a/<short>/`, une page qui renvoie à l'activité |
| `activities[].url` | texte, facultatif | son adresse complète (la courte quand il y a `short`), pour le PDF ; absente si `metadata.toml` n'a pas `site` |

## Changer le format

1. Changer `outputs.py` et les lecteurs concernés.
2. `cd tools && OCOTS_UPDATE=1 python3 -m tests.test_contrat` réécrit l'exemple : relire son diff.
3. Mettre à jour cette page ; le test échoue tant qu'un champ manque ou est en trop.
