# ontology/export/

L'ontologie certifiée des trois sources de Calorvia, exportée d'auto-ontology le 9 décembre 2026.

- Les choix (SQL Server, modèles, données personnelles) sont expliqués dans [docs/ontologie.md](../../docs/ontologie.md).
- Les tests et corrections, question par question, avec les exemples avant et après, sont dans [docs/certification.md](../../docs/certification.md).

## Les fichiers

| Fichier | Contenu |
|---|---|
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Le modèle au format Apache Ossie : les tables des 3 bases, leurs colonnes, descriptions et exemples de valeurs. |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Les 50 termes, devenus des concepts Ossie (`SalesRepresentative`, `Invoice`…), avec leurs relations. |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Le lien entre chaque concept et les tables et colonnes du modèle. |
| [`auto-ontology-model.yaml`](auto-ontology-model.yaml) | Le même modèle au format d'auto-ontology. |
| [`glossaire.json`](glossaire.json) | Les 11 définitions du glossaire (« résultat net », « EBITDA », « accident du travail »…), absentes des deux formats. |

## L'état exporté

| | |
|---|---|
| Outil | auto-ontology v1.3.0 et ses cinq correctifs, image `afe9309dddb6` ([ontology/README.md](../README.md)) |
| Modèles locaux | Qwen 3.8 27B à température 0, BGE-M3 (vecteurs de 1 024 dimensions) et BGE-Reranker-v2-M3 ([docs/modeles.md](../../docs/modeles.md)) |
| Bases | compta (PostgreSQL, 14 tables), paie (PostgreSQL, 13 tables, sans `employees`), ERP GESPRO (SQL Server, 23 tables, lu par le connecteur de la PR #512) |
| Contenu | 50 termes, 327 attributs de colonne, 75 clés étrangères reprises en 75 liens entre termes |
| Certifié | 10 termes (nom et description : les 9 termes de l'ERP renommés, et Invoice), 31 descriptions de colonnes, 2 attributs (`Invoice Type`, `Net Amount`) et les 11 définitions du glossaire |
| Résultat | Q1 à Q11 justes sur cet état ; Q12 exclue (la paie d'une personne) |

## Ce que l'export ne garde pas

- **Les marques de certification.** Ni le format d'auto-ontology ni Ossie ne les gardent. Le tableau ci-dessus les résume, et [docs/certification.md](../../docs/certification.md) en donne le détail.
- **Le glossaire.** Il est dans la base de l'interface (`frontend.acronyms`), pas dans le modèle : d'où `glossaire.json`. Pour le remettre, on recrée chaque définition dans l'interface (*Settings*), ou par un `INSERT` dans `frontend.acronyms`.
- **Les étiquettes de données personnelles.** [`ontology/pii_corrections.py`](../pii_corrections.py) les refait.

auto-ontology sait réimporter les deux formats (`import_model` dans `auto_ontology/server/model_interchange/service.py`). Par défaut, l'import remplace tout le modèle en place. Ce chemin n'a pas été testé dans ce projet.

## La relecture

Un export peut contenir des données réelles. Celui-ci a été relu le 9 décembre 2026, avant d'être commité :

- **Secrets** : aucun mot de passe, aucune adresse de connexion, aucun nom de compte.
- **Données personnelles** : on a cherché dans les 5 fichiers les vraies valeurs des 44 colonnes étiquetées comme personnelles, et celles de `employees` (noms, e-mails, matricules, numéro national, IBAN, adresse). Aucune personne n'y est. Les 36 correspondances sont des coïncidences : des comptes techniques (`COMPTA`, `BATCH`, `EXPED`, `PROD`), une banque, des mots courants (« Ventes », un type de site), et des nombres égaux par hasard (un code postal, un prix, un montant de facture, une année).
- **Les barèmes** : les exemples de `salary_scales.min_monthly` sont gardés. Ce sont les minimums mensuels par classe (16 lignes), pas la paie d'une personne.

## Refaire l'export

Depuis la racine du projet, auto-ontology démarré. On exporte d'abord dans `ontology/snapshots/`, ignoré par git, et on ne copie ici qu'après relecture.

```bash
D=ontology/snapshots/$(date +%F)
mkdir -p $D

docker exec -i auto-ontology python - > $D/auto-ontology-model.yaml <<'EOF'
import sys
from auto_ontology.server.model_interchange import service
from auto_ontology.server.model_interchange.schemas import ExportRequest
sys.stdout.write(service.export_model(ExportRequest()))
EOF

docker exec -i auto-ontology python - > $D/ossie-model.zip <<'EOF'
import sys
from auto_ontology.server.model_interchange import service
from auto_ontology.server.model_interchange.schemas import ExportRequest, ModelFormat
sys.stdout.buffer.write(service.export_ossie_documents(ExportRequest(format=ModelFormat.OSSIE, include_ontology=True)))
EOF
unzip -o -d $D/ossie $D/ossie-model.zip

docker exec -i postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA' <<'EOF' | python3 -m json.tool --no-ensure-ascii > $D/glossaire.json
SELECT json_agg(json_build_object('name', name, 'description', description) ORDER BY name)
FROM frontend.acronyms;
EOF
```
