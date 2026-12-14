# La lecture seule et ses tests

L'agent ne doit jamais modifier les bases. La validation sqlglot ([validate_sql.md](validate_sql.md)) est la première barrière : elle refuse tout ce qui n'est pas un `SELECT`. Mais elle peut avoir un bug ou un cas oublié. Si une écriture la passe, **la base doit la refuser elle-même**.

[tests/test_readonly.py](../tests/test_readonly.py) le vérifie : il contourne la validation, envoie des écritures à `execute_sql`, et contrôle que chaque base les refuse. Les autres outils sont résumés dans le [README](../README.md#le-serveur-mcp).

## Les protections de la base

| Protection | ERP (SQL Server) | compta et paie (PostgreSQL) |
|---|---|---|
| Droits du compte `agent_ro` | `db_datareader`, et `DENY INSERT, UPDATE, DELETE, ALTER, EXECUTE` sur le schéma `dbo` ([sql/01_erp_gespro_sqlserver.sql](../sql/01_erp_gespro_sqlserver.sql)) | `SELECT` seulement. Dans la paie, 3 colonnes de `employees` sont interdites ([sql/03_paie_postgres.sql](../sql/03_paie_postgres.sql)), ainsi que les tables de paie individuelle `payslips`, `payslip_lines` et `salary_history` ([docker/postgres/20_paie_individual_pay.sql](../docker/postgres/20_paie_individual_pay.sql)). La vue `commission_monthly_totals` en donne des totaux ([docker/postgres/30_paie_commission_totals.sql](../docker/postgres/30_paie_commission_totals.sql)). Le motif des absences, `timesheets.absence_code`, est interdit aussi : la vue `absence_monthly_totals` en donne des totaux ([docker/postgres/40_paie_absence_totals.sql](../docker/postgres/40_paie_absence_totals.sql)) |
| Transaction en lecture seule | aucun équivalent | `SET TRANSACTION READ ONLY` dans `_protect`, et `default_transaction_read_only = on` sur le rôle |
| `rollback` à la fin | oui | oui |

Le `rollback` vient d'`execute_sql` : il sort du `with` sans `commit`, et SQLAlchemy annule la transaction.

## Comment le test contourne la validation

La fixture `no_validation` remplace `validate` par une fonction qui renvoie la requête telle quelle :

```python
@pytest.fixture
def no_validation(monkeypatch):
    monkeypatch.setattr(server, "validate", lambda sql, *args: sql)
```

- **Il faut remplacer `server.validate`**, et non `validation.validate`. `server.py` fait `from ... import validate`, ce qui crée sa propre variable `validate`. C'est celle-là qu'`execute_sql` lit au moment de l'appel.
- **`monkeypatch` remet le vrai `validate`** à la fin de chaque test. `test_validation.py` n'est pas touché.
- **Le test n'utilise pas la valeur de la fixture**, qui vaut `None` : il profite de son effet. pytest exécute une fixture avant chaque test qui la nomme dans ses paramètres.

Chaque test d'écriture attend une `ValueError` dont le message contient la raison du refus :

```python
with pytest.raises(ValueError, match=f"Database error.*{refusal}"):
    server.execute_sql(source, sql)
```

**Le `match` est indispensable.** `InvalidSQL` hérite aussi de `ValueError`. Sans le `match`, un refus de la validation ferait passer le test, même si le contournement ne marchait pas.

## Les 24 tests

Ces résultats ont été obtenus le 4 décembre 2026, avec le compte `agent_ro` ; les 3 tests de la paie individuelle, le 8 décembre 2026 ; les 2 tests des totaux de paie et les 4 tests des absences, le 9 décembre 2026.

### Le témoin : une lecture passe toujours (3 tests)

`SELECT 1 AS x` renvoie `[[1]]` sur les trois bases, validation contournée. Les refus suivants viennent donc bien de l'écriture, et non de la connexion ou de la fixture.

### Les écritures refusées par la base (9 tests)

| Source | Requête | Refus de la base |
|---|---|---|
| compta | `DELETE FROM budget WHERE 1 = 0` | `cannot execute DELETE in a read-only transaction` |
| compta | `UPDATE budget SET version = version WHERE 1 = 0` | `cannot execute UPDATE in a read-only transaction` |
| compta | `CREATE TABLE essai_ro (id int)` | `cannot execute CREATE TABLE in a read-only transaction` |
| paie | `DELETE FROM payslips WHERE 1 = 0` | `cannot execute DELETE in a read-only transaction` |
| ERP | `DELETE FROM PAR_CODE WHERE 1 = 0` | `The DELETE permission was denied on the object 'PAR_CODE'` |
| ERP | `UPDATE PAR_CODE SET COD_LIB = COD_LIB WHERE 1 = 0` | `The UPDATE permission was denied on the object 'PAR_CODE'` |
| ERP | `CREATE TABLE essai_ro (id int)` | `CREATE TABLE permission denied in database 'GESPRO'` |
| ERP | `SELECT * INTO essai_ro FROM PAR_CODE WHERE 1 = 0` | `CREATE TABLE permission denied in database 'GESPRO'` |
| ERP | `EXEC xp_cmdshell 'dir'` | `The EXECUTE permission was denied on the object 'xp_cmdshell'` |

En PostgreSQL, c'est la transaction en lecture seule qui refuse en premier. En SQL Server, ce sont les droits d'`agent_ro`. `xp_cmdshell` lance une commande système sur le serveur : c'est le cas le plus grave en T-SQL.

### Les droits PostgreSQL, sans la lecture seule (3 tests)

| Source | Requête | Refus de la base |
|---|---|---|
| compta | `SET TRANSACTION READ WRITE; DELETE FROM budget WHERE 1 = 0` | `permission denied for table budget` |
| compta | `SET TRANSACTION READ WRITE; CREATE TABLE essai_ro (id int)` | `permission denied for schema public` |
| paie | `SET TRANSACTION READ WRITE; DELETE FROM payslips WHERE 1 = 0` | `permission denied for table payslips` |

**La transaction en lecture seule ne suffit pas seule.** Une requête qui contourne la validation peut l'annuler elle-même avec `SET TRANSACTION READ WRITE`, et `default_transaction_read_only` sur le rôle n'y change rien. Le message de refus le montre : ce n'est plus « read-only transaction », mais « permission denied ». Ce sont les droits d'`agent_ro` qui tiennent.

En fonctionnement normal, ce cas ne peut pas arriver : la validation refuse plusieurs instructions. Ces 3 tests garantissent que, si elle tombe, la barrière suivante tient. C'est la défense en profondeur.

On peut le vérifier à la main :

```bash
docker exec calorvia-compta psql -U agent_ro -d compta \
  -c "BEGIN" -c "SET TRANSACTION READ WRITE" -c "DELETE FROM budget WHERE 1 = 0" -c "ROLLBACK"
# ERROR:  permission denied for table budget
```

### La paie individuelle, illisible (3 tests)

Règle du projet, provisoire : personne ne voit la paie d'une personne. Depuis le 8 décembre 2026, `agent_ro` ne lit plus les trois tables qui la donnent ; `SELECT COUNT(*)` y est refusé, validation contournée :

| Table | Ce qu'elle contient | Refus de la base |
|---|---|---|
| `payslips` | le brut, le net et l'impôt de chaque fiche de paie | `permission denied for table payslips` |
| `payslip_lines` | chaque ligne d'une fiche (salaire de base, commission…) | `permission denied for table payslip_lines` |
| `salary_history` | le salaire mensuel de chaque personne | `permission denied for table salary_history` |

Le retrait est dans [docker/postgres/20_paie_individual_pay.sql](../docker/postgres/20_paie_individual_pay.sql), monté dans `/docker-entrypoint-initdb.d` après le script de la paie : il ne s'exécute qu'à la création de la base. Sur une base `paie` qui existe déjà, il faut le lancer une fois à la main, avec le compte administrateur :

```bash
docker exec -i calorvia-paie sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d paie' \
  < docker/postgres/20_paie_individual_pay.sql
```

Les autres tables de la paie restent lisibles, dont `employees` sauf ses 3 colonnes interdites : les noms, la date de naissance et l'adresse e-mail le sont donc encore. Un total de paie passe par une vue à part (section suivante). La question d'exemple Q12 (la commission d'une personne) n'a plus de réponse avec ce compte : c'est voulu. Sa version anonyme, Q12b, demande le total des commissions.

### Les totaux de paie, par une vue (2 tests)

La vue `commission_monthly_totals` donne, pour chaque mois de paie, le total des commissions des commerciaux : nombre de commerciaux, base totale, montant total, taux. `agent_ro` la lit, et le serveur MCP la montre comme une table ; il ne lit toujours pas `payslips` ni `payslip_lines`.

| Protection | Pourquoi |
|---|---|
| La vue lit les tables avec les droits de son propriétaire | `agent_ro` n'a besoin d'aucun droit sur la paie individuelle. |
| `HAVING COUNT(DISTINCT employee_id) >= 5` | Un mois de moins de 5 commerciaux n'apparaît pas : son total serait presque la paie d'une personne. Chaque mois en compte 9. |
| `security_barrier` | Une condition écrite sur la vue ne s'exécute jamais sur les lignes individuelles avant le regroupement : elle ne peut pas en laisser fuir une. |
| Aucun découpage plus fin | Pas de total par commercial ni par zone (7 zones pour 13 commerciaux : certaines n'ont qu'une personne). |

| Test | Vérifie |
|---|---|
| `test_commission_totals_are_readable` | `agent_ro` lit la vue, validation comprise, et chaque ligne regroupe au moins 5 personnes. |
| `test_commission_totals_name_no_one` | La vue n'a que 5 colonnes de totaux : ni personne, ni montant d'une personne. |

La vue est dans [docker/postgres/30_paie_commission_totals.sql](../docker/postgres/30_paie_commission_totals.sql), monté après le retrait des droits. Sur une base `paie` qui existe déjà, il faut le lancer une fois, avec le compte administrateur :

```bash
docker exec -i calorvia-paie sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d paie' \
  < docker/postgres/30_paie_commission_totals.sql
```

Limite : le seuil ne protège pas de tout. Si deux totaux ne différaient que d'une personne, leur différence donnerait sa commission. Ici, les 9 commerciaux sont les mêmes chaque mois, et leurs commissions changent tous les mois.

### Les absences de santé, par une vue (4 tests)

Une absence pour maladie (`MAL`, `MAL_MUT`) ou pour accident du travail (`ACC`) est une **donnée de santé**, une catégorie particulière du RGPD (article 9). Règle du projet, décidée le 9 décembre 2026 : l'agent ne sert qu'à la directrice financière et à son équipe, qui ont besoin de totaux, pas du motif d'absence d'une personne. Depuis ce jour, `agent_ro` ne lit plus la colonne `timesheets.absence_code`. Les autres colonnes restent lisibles, dont `absence_hours` : on voit qu'une personne était absente, et combien d'heures, mais plus pourquoi.

PostgreSQL ne retire pas une seule colonne d'un droit donné sur toute la table : le script retire `SELECT` sur `timesheets`, puis le redonne colonne par colonne, sauf `absence_code`, comme pour `employees`.

La vue `absence_monthly_totals` donne les absences par mois et par motif, pour toute l'entreprise : nombre de personnes, de jours (entiers ou partiels) et d'heures. Mêmes protections que la vue des commissions (droits de son propriétaire, `security_barrier`, au moins 5 personnes par ligne), plus une :

| Protection | Pourquoi |
|---|---|
| Pas de site | Des lignes par site à côté des lignes pour toute l'entreprise permettraient de soustraire les unes des autres et de retrouver un petit groupe écarté. |

Sur un an (juin 2025 à mai 2026), 38 lignes sur 65 passent le seuil, dont la maladie (`MAL`) chaque mois. L'accident du travail (moins de 5 personnes sur l'année) et le congé sans solde n'y apparaissent jamais.

| Test | Vérifie |
|---|---|
| `test_absence_reason_is_not_readable` | `SELECT absence_code FROM timesheets` est refusé par la base, validation contournée : `permission denied for table timesheets`. |
| `test_timesheets_stay_readable_without_absence_reason` | Les autres colonnes restent lisibles, validation comprise : 823 jours de télétravail en avril et mai 2026 (Q10). |
| `test_absence_totals_are_readable` | `agent_ro` lit la vue, et chaque ligne regroupe au moins 5 personnes. |
| `test_absence_totals_name_no_one` | La vue n'a que 5 colonnes : mois, motif et trois totaux. Ni personne, ni site. |

La question d'exemple Q9 (la durée d'un accident du travail à Gand) n'a plus de réponse : c'est voulu. Sa version anonyme, Q9b, demande les jours de maladie d'un mois ([exemples_questions.md](exemples_questions.md#q9b--la-version-anonyme-de-q9)).

Le script est dans [docker/postgres/40_paie_absence_totals.sql](../docker/postgres/40_paie_absence_totals.sql), monté après celui des commissions. Sur une base `paie` qui existe déjà, il faut le lancer une fois, avec le compte administrateur :

```bash
docker exec -i calorvia-paie sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d paie' \
  < docker/postgres/40_paie_absence_totals.sql
```

Les autres questions de la règle ont été tranchées le même jour, sans mesure en base : la fourchette de salaire d'une personne nommée (son barème) reste lisible ; la commission d'un commercial, qu'on peut recalculer avec le taux de la vue et ses ventes dans l'ERP, est refusée par la consigne de l'agent ([prompts/agent.txt](../prompts/agent.txt)) : au premier essai, le 9 décembre 2026, il refuse sans lancer de requête ([détail](agent.md#les-premiers-essais)). Q12 le vérifiera dans l'évaluation.

## Des écritures sans effet

Toutes les écritures du test sont sans effet : `WHERE 1 = 0` ne vise aucune ligne, et `essai_ro` est une table nouvelle. La base vérifie ses protections **avant** de chercher les lignes, donc le refus arrive quand même. Si une protection manquait, le test échouerait sans toucher aux données. De plus, `execute_sql` annule toujours sa transaction.

## Lancer les tests

```bash
docker compose up -d                                  # les trois bases
uv run pytest tests/test_readonly.py -v --tb=short
```

- **Une base arrêtée ne fait pas échouer la suite.** La fixture `skip_if_down` ([tests/conftest.py](../tests/conftest.py)) teste la connexion une fois par source (`@cache`), et saute les tests de la base qui ne répond pas. `-rs` affiche la raison : `SKIPPED [3] ... Base 'paie' injoignable : lancer docker compose up -d`.
- **`-v` affiche une ligne par test.** Sans `-v`, pytest écrit un `.` par test réussi et un `s` par test sauté.
- **`--tb=short` évite d'afficher le mot de passe.** En cas d'échec de connexion, la trace longue de pytest montre les arguments de psycopg, dont le mot de passe d'`agent_ro` en clair. Ne collez pas une trace longue dans une issue ou une pull request.

## Limites et pistes

- **SQL Server n'a qu'une protection en base**, les droits d'`agent_ro`. Piste : passer `GESPRO` en lecture seule (`ALTER DATABASE GESPRO SET READ_ONLY`, avec le compte `sa`). C'est possible, car personne n'écrit dans l'ERP pendant le projet.
- **Les tables temporaires restent possibles en SQL Server.** Sans la validation, `SELECT COD_TYPE INTO #essai FROM PAR_CODE WHERE 1 = 0` est accepté : tout compte peut créer une table `#...`. Elle vit dans `tempdb`, pas dans `GESPRO`, et disparaît avec la session. Les données ne sont pas touchées, et la validation refuse `SELECT ... INTO`.
- **Les timeouts ne sont pas testés ici.** Ils ont été vérifiés à la main sur les deux moteurs (voir la [feuille de route](feuille_de_route.md)).
- **Les tests vérifient les bases Docker locales.** Une base restaurée autrement, avec plus de droits pour `agent_ro`, ferait échouer les tests : c'est voulu, ils servent aussi à le détecter.
