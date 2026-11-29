# OrdoPlan

## Composition du binôme

| Rôle | Nom | Identifiant GitHub | Contribution de la semaine - (en cours) |
| --- | --- | --- | --- |
| Membre A | Mehdi Benjelloun | [@mehdibn09](https://github.com/mehdibn09) | Cadrage des trois cas d'usage et préparation de l'environnement |
| Membre B | Oussama Kamil | [@oussamak05](https://github.com/oussamak05)  | Cadrage et validation de l'environnement |

Assistant d’ordonnancement multimodal et agentique pour un atelier d’usinage fictif. OrdoPlan transforme des ordres de fabrication et des gammes en planning, recalcule ce planning lors d’un aléa et prépare sa publication dans un MES simulé.

**CP-SAT** calcule les affectations et les horaires. Un contrôleur indépendant vérifie les contraintes. Le chef d’atelier approuve le contenu exact du planning avant toute publication.

![Exemple de planning OrdoPlan](reports/interface_planning.png)

## Démarrage local

Prérequis Docker Desktop avec Compose et ports locaux **8000** et **8501** disponibles. Depuis la racine du dépôt, exécuter :

```bash
docker compose -f docker-compose.compact.yml up --build -d
docker compose -f docker-compose.compact.yml ps
```

- [Interface Streamlit](http://localhost:8501)
- [Documentation interactive de l’API](http://localhost:8000/docs)
- Compte local de démonstration **`chef`** et mot de passe public **`OrdoPlan-demo-2026!`**. Les comptes `planif`, `lecture` et `chef2` permettent d’essayer les rôles et l’isolation par atelier. Garder ce profil sur l’interface de bouclage locale.

Le profil compact regroupe Streamlit, FastAPI et MCP avec Qdrant local. La [procédure d’installation](docs/installation.md) décrit la topologie à services séparés et le démarrage natif. Sous Windows, ce dernier utilise Python **3.12**, Tesseract, [`scripts/install.ps1`](scripts/install.ps1) et [`run.bat`](run.bat).

## Démonstration

1. Dans **Atelier & planning**, calculer le planning initial `demo`.
2. Dans **Documents & photos**, essayer la photo de l’afficheur CNC-B. Confirmer la machine et renseigner le début et la durée de l’arrêt avant de lancer le recalcul.
3. Comparer le Gantt et les déplacements. Ajouter l’urgence OF-109 pour mesurer l’effet sur les retards. Les opérations engagées restent gelées.
4. Dans **Validation MES**, relire le brouillon et l’approuver avant de publier. Une répétition de la même publication est idempotente.
5. Essayer l’ordre papier, l’image illisible et une question documentaire comme « Quel est le temps de réglage d’ALU vers ACIER ? ». Ouvrir la page citée dans l’interface.

Le [scénario reproductible](docs/demonstration.md) choisit une frontière de panne compatible avec le gel dans le planning effectivement calculé. Sur les données livrées, les fins de planning observées sont **13 h 30**, **15 h 30** après panne et **16 h 30** après l’urgence, avec **60 minutes** de retard pondéré à la dernière étape.

## Architecture

| Composant | Rôle |
|---|---|
| Streamlit et FastAPI | Import ERP, analyse photo, consultation des sources, comparaison et approbation |
| LangGraph et MCP | Orchestration, accès aux commandes et états machine, interruption pour validation, publication MES |
| OR-Tools CP-SAT | Éligibilité, non-chevauchement, changements de série, ressources et matière. Objectifs dans l’ordre : retard pondéré, stabilité, date de fin |
| Contrôleur Python | Vérification indépendante des contraintes et calcul des écarts entre plannings |
| LangChain, Qdrant et reranking | Recherche dans le corpus autorisé et citations structurées |
| Tesseract et modèles locaux | Extraction et comparaison des champs lisibles, avec confirmation humaine |

Les [choix d’architecture](docs/cadrage_et_architecture.md), le [modèle d’optimisation](docs/modele_optimisation.md) et les [contrôles de sécurité](docs/securite.md) détaillent les contrats entre ces composants.

## Profils de lecture et de recherche

| Profil | Configuration | Utilisation |
|---|---|---|
| Démo CPU | OCR Tesseract, recherche lexicale et vectorisation légère | Profil par défaut, sans téléchargement de poids |
| Lecture imprimée | `ORDOPLAN_MODEL_MODE=vlm`, `ORDOPLAN_VLM_BACKEND=trocr` | TrOCR lit les lignes d’un afficheur ou d’un ordre imprimé. L’interface affiche les valeurs concordantes avec Tesseract |
| Profil neuronal | SmolVLM en option, embeddings multilingues, CLIP et reranker neuronal selon la configuration | Télécharger les poids verrouillés et activer les composants souhaités |

Le profil TrOCR s’installe avec `requirements-neural.txt` et `python -m scripts.download_models trocr`. Les [instructions d’activation](docs/installation.md#modèles-ouverts-locaux) et les [révisions des modèles](models/models.lock.json) sont versionnées. Les poids sont téléchargés séparément. Les lectures incertaines signalent les champs à confirmer.

## Tests et évaluation

Dans un environnement Python 3.12 avec Tesseract installé :

```bash
python -m pip install -r requirements-dev.txt
ruff check src scripts tests
python -m pytest -q
python -m scripts.evaluate
python -m scripts.ingest --verify
python -m scripts.scan_secrets
```

| Vérification | Résultat observé et périmètre |
|---|---|
| Tests automatisés | 74 tests unitaires et d’intégration |
| Évaluation synthétique CPU | 150 scénarios. Sur les 30 cas d’ordonnancement, aucune violation détectée et retard pondéré au plus égal à EDD et FIFO |
| Lecture TrOCR | 7 champs concordants sur les deux exemples lisibles. L’image floue a déclenché une demande de clarification |
| Reranking neuronal | 1 000 triplets synthétiques, séparés par document en ensembles de 600, 200 et 200. Aucun gain démontré sur ce jeu après adaptation |
| Parcours HTTP/MCP | Photo, replanification, approbation, publication et répétition idempotente exercées sur le MES simulé |

Voir le [protocole d’évaluation](docs/evaluation_protocole.md), les [résultats](reports/evaluation.json), les [métriques du reranker](reports/neural_reranker_metrics.json) et les [essais de déploiement](docs/deploiement_verifie.md). Les rapports enregistrés décrivent le périmètre et l’environnement de chaque essai.

## Périmètre et état du cahier des charges

Le dépôt contient **40 PDF synthétiques**, **50 instances et un scénario fil rouge**, les **1 000 triplets**, le code, les prompts et les tests. La [matrice de conformité](docs/matrice_conformite.md) relie les exigences et les livrables.

- Le prototype couvre un atelier mono-site et une opération par OF. Un arrêt incompatible avec une opération gelée est signalé au chef d’atelier.
- Les réponses documentaires sont extractives et les explications du planning sont construites à partir des écarts calculés. L’étape de génération d’une explication par VLM à partir des preuves et du planning reste à compléter.
- Le corpus visuel indexe des images de pages. L’extraction de figures individuelles et la vérification systématique de chaque valeur contre sa source restent à étendre.
- L’essai avec un praticien, le benchmark sur GPU de 24 Go et le parcours Telegram réel restent à valider. Le MES est simulé. Voir la [fiche de limites](docs/fiche_de_limites.md).

## Dépôt et publication

`src/` contient l’application, `data/` les données de démonstration, `prompts/` les instructions versionnées, `tests/` les tests et `reports/` les rapports. Le [guide utilisateur](docs/guide_utilisateur.md) couvre le parcours complet. Le [workflow GitHub Actions](.github/workflows/ci.yml) lance les tests, le contrôle des secrets et l’audit du verrou de dépendances.

Les secrets locaux, états d’exécution, poids téléchargés, archives et livrables bureautiques générés sont exclus par [`.gitignore`](.gitignore). L’archive de remise avec les livrables se génère avec `python -m scripts.release`.

Le code original d’OrdoPlan est sous [GNU AGPL v3](LICENSE) (`AGPL-3.0-only`). Les attributions et les licences des données, dépendances et modèles figurent dans la [notice](NOTICE.md).
