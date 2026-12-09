# ontology/export/

L'ontologie des trois sources de Calorvia, exportée d'auto-ontology le 9 décembre 2026, après l'ajout de la vue des absences agrégées. Elle contient les certifications enregistrées, mais les formats d'export ne conservent pas les marques.

- Les choix (SQL Server, modèles, données personnelles) sont expliqués dans [docs/ontologie.md](../../docs/ontologie.md).
- Les tests et corrections, question par question, avec les exemples avant et après, sont dans [docs/certification.md](../../docs/certification.md).

## Les fichiers

| Fichier | Contenu |
|---|---|
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Le modèle au format Apache Ossie : les tables des 3 bases, leurs colonnes, descriptions et exemples de valeurs. |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Les 49 termes, devenus des concepts Ossie (`SalesRepresentative`, `Invoice`…), avec leurs relations. |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Le lien entre les concepts et les tables et colonnes du modèle (38 concepts sur 49, voir plus bas). |
| [`auto-ontology-model.yaml`](auto-ontology-model.yaml) | Le même modèle au format d'auto-ontology. |
| [`glossaire.json`](glossaire.json) | Les 12 définitions du glossaire (« résultat net », « EBITDA », « accident du travail »…), absentes des deux formats. |

## L'état exporté

| | |
|---|---|
| Outil | auto-ontology v1.3.0 et ses six correctifs, image `eb5508a74a44`, reconstruite le 9 décembre 2026 ([ontology/README.md](../README.md)) |
| Modèles locaux | Qwen 3.8 27B à température 0, BGE-M3 (vecteurs de 1 024 dimensions) et BGE-Reranker-v2-M3 ([docs/modeles.md](../../docs/modeles.md)) |
| Bases | compta (PostgreSQL, 14 tables) ; paie (PostgreSQL, 10 tables et les vues `commission_monthly_totals` et `absence_monthly_totals`, sans `employees` ni la paie individuelle : `payslips`, `payslip_lines`, `salary_history`) ; ERP GESPRO (SQL Server, 23 tables, lu par le connecteur de la PR #512) |
| Contenu | 49 termes, 317 attributs de colonne, 3 attributs SQL (`Net Invoice Amount`, `Credit Note Filter`, `Total Net Revenue`), 69 clés étrangères et 70 liens sémantiques entre termes |
| Certifications connues | 13 termes, nom et description (les 9 termes de l'ERP renommés, `Invoice`, `Monthly Commission Summary`, et les deux termes de la paie `Timesheet` et `Monthly Absence Total`) ; 2 descriptions de tables (`amortissement`, `STK_MVT`) ; 40 descriptions de colonnes ; 2 attributs de colonne (`Invoice Type`, `Net Amount`) ; les 3 attributs SQL ; les 12 définitions du glossaire. |
| Résultat | Q1 à Q11, Q12b et Q9b justes ; Q9 (accident du travail) refusée, car aucun chiffre n'est disponible sous le seuil d'anonymat. Q12 (la paie d'une personne) reste sans réponse : l'agent ne peut plus lire les fiches de paie. |

Le terme `Daily Timesheet` a été remplacé par `Timesheet`. La vue `absence_monthly_totals` et son terme `Monthly Absence Total` ont été ajoutés ; la colonne de motif `timesheets.absence_code` n'est plus exportée. La vue ne donne des totaux que pour les motifs comptant au moins cinq personnes. `timesheets.timesheet_id` est marquée unique dans le catalogue d'auto-ontology : c'est la clé primaire (156 223 valeurs distinctes), que la compilation n'avait pas mesurée.

## Les attributs SQL

La compilation de la vue a aussi tiré de l'historique du chat un attribut SQL sur `Invoice` : `Net Invoice Amount`, le montant hors taxes, négatif pour un avoir. Son SQL généré était faux : il mettait le `CASE` dans un `WHERE`, et SQL Server le refusait. Il a été corrigé à la main, puis certifié :

```sql
SELECT CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END FROM dbo.VTE_FACT
```

Dans `auto-ontology-model.yaml`, il est donc rangé sous `manual`, et non plus sous `sql`. Dans Ossie, c'est un champ calculé du dataset `invoice` : la version fausse y devenait un drapeau oui/non (`Boolean`) de la facture. Le détail est dans [docs/certification.md](../../docs/certification.md#lattribut-sql-net-invoice-amount).

La compilation quotidienne du 9 décembre en a tiré deux autres de l'historique du chat, sur le même terme : `Credit Note Filter` (les avoirs, `FAC_TYPE = 'A'`) et `Total Net Revenue` (factures moins avoirs, la somme de `Net Invoice Amount`). Leur SQL est juste sur l'ERP ; ils ont reçu une description en français et sont certifiés. Ils gardent leur nom : la compilation de chaque jour ne les recréera pas. Dans Ossie, `credit_note_filter` est un champ oui/non de la facture (« est un avoir ») et `total_net_revenue` un calcul. L'export sort tel quel d'auto-ontology, sans retouche à la main. Le détail est dans [docs/certification.md](../../docs/certification.md#les-attributs-sql-credit-note-filter-et-total-net-revenue).

## Ce que l'export ne garde pas

- **Les marques de certification.** Ni le format d'auto-ontology ni Ossie ne les gardent. Le tableau ci-dessus les résume, et [docs/certification.md](../../docs/certification.md) en donne le détail.
- **Le glossaire.** Il est dans la base de l'interface (`frontend.acronyms`), pas dans le modèle : d'où `glossaire.json`. Pour le remettre, on recrée chaque définition dans l'interface (*Settings*), ou par un `INSERT` dans `frontend.acronyms`.
- **Les étiquettes de données personnelles.** [`ontology/pii_corrections.py`](../pii_corrections.py) les refait.
- **Les clés primaires de compta et de paie.** Les 24 tables PostgreSQL en ont une dans leur base, mais l'export n'en donne aucune ; il donne celles des 23 tables de l'ERP. Ossie identifie alors une table par les colonnes que visent des clés étrangères. Une table que rien ne vise devient un concept sans correspondance dans `mapping.yaml` : c'est le cas pour 10 concepts sur 48. Depuis le retrait des fiches de paie, `payroll_runs`, `payroll_elements` et `employment_contracts` sont dans ce cas, comme la vue, qui n'a pas de clé.

auto-ontology sait réimporter les deux formats (`import_model` dans `auto_ontology/server/model_interchange/service.py`). Par défaut, l'import remplace tout le modèle en place. Ce chemin n'a pas été testé dans ce projet.

## La relecture

Un export peut contenir des données réelles. Celui-ci a été relu le 9 décembre 2026, avant d'être commité, puis relu de nouveau après l'ajout de la vue des absences (mêmes résultats) :

- **Secrets** : aucun mot de passe, aucune adresse de connexion, aucun nom de compte.
- **Données personnelles** : on a cherché dans les 5 fichiers les vraies valeurs des 44 colonnes étiquetées comme personnelles (les 29 encore étiquetées et les 15 des trois tables de paie retirées), et celles de `employees` (noms, e-mails, matricules, numéro national, IBAN, adresse). Aucune personne n'y est. Les 34 correspondances sont des coïncidences :
  - des comptes techniques (`COMPTA`, `BATCH`, `EXPED`) ;
  - une banque ;
  - des mots courants (« Ventes », un type de site) ;
  - des nombres égaux par hasard : des années, des quantités, des numéros de commande ou de facture, un code postal, un prix unitaire, un montant de facture et des minimums du barème.
- **Les vues** : les exemples de `commission_monthly_totals` sont des totaux par mois (au moins 5 commerciaux par ligne), sans nom ni montant individuel ; ceux de `absence_monthly_totals` ne sont que les codes d'absence (`MAL`, `CONG`…), sans aucun total.
- **`timesheets`** : seules `shift` (4 équipes) et `validated` (vrai ou faux) ont des exemples. `employee_id` et les heures, étiquetés comme personnels, n'en ont pas ; `absence_code` n'est plus exporté.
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
