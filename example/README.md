# La moyenne

Ce dépôt est privé : c'est la source unique, écrite en Markdown dans `content/`. Une commande, `./build`, en tire le PDF et le site. Le dépôt public, [`organisation/exemple`](https://github.com/organisation/exemple), reçoit les documents produits, jamais les sources.

## Construire

```bash
git clone --recurse-submodules https://github.com/organisation/exemple.dev
cd exemple.dev
git config core.hooksPath .githooks   # une fois : le contrôle des données personnelles à chaque commit
./build test         # les contrôles du dépôt
./build pdf          # les PDF -> out/fr/pdf/
./build site         # le site -> render/_site/
./build serve        # la version de relecture, reconstruite à chaque modification
```

`./build help` liste toutes les commandes. Dans un clone déjà fait, `git submodule update --init` met les sous-modules à la version épinglée.

Il faut Python 3.11 ou plus et Quarto 1.11 (1.6 convient encore) ; pour les PDF et les figures du site, TeX Live et poppler.

## Se repérer

| Dossier ou fichier | Ce qu'il contient |
|---|---|
| `content/` | le texte, les figures, les métadonnées ; `structure.toml` donne la liste des fichiers |
| `build.toml` | les étapes et les contrôles actifs de `./build` |
| `render/` | la mise en page du site |
| `publication.toml`, `scripts/publier` | ce qui part vers le dépôt public, et la commande qui l'envoie, par PR |
| `tools/` | le moteur, [`ocots/doc-engine`](https://github.com/ocots/doc-engine) ; pour écrire : [`tools/docs/writing.md`](https://github.com/ocots/doc-engine/blob/main/docs/writing.md) |
| `template/`, `render/ocots-style/` | le style des PDF, celui du site |
| `conventions/`, `rules/` | les règles de rédaction, les règles communes de travail |
| `publication/` | l'outil de publication |

`tools/`, `template/`, `render/ocots-style/`, `conventions/`, `rules/` et `publication/` sont des sous-modules, épinglés sur une version : on ne les modifie jamais ici.

## Contribuer

Les règles sont dans [`AGENTS.md`](AGENTS.md), pour un humain comme pour un agent.

## Licences

Contenu sous CC BY 4.0, code sous MIT : voir [`LICENSE.md`](LICENSE.md).
