# Monter les trois bases de données du projet text-to-SQL

Ce guide explique comment restaurer les trois sources de données de Calorvia SA à partir des fichiers `.sql` fournis : un ERP sur SQL Server et deux bases PostgreSQL (comptabilité et paie). Tout tourne dans Docker.

| Source        | Moteur          | Base       | Port sur votre machine | Fichier                             |
| ------------- | --------------- | ---------- | ---------------------- | ----------------------------------- |
| ERP GesPro 7  | SQL Server 2022 | `GESPRO` | 1433                   | `sql/01_erp_gespro_sqlserver.sql` |
| Comptabilité | PostgreSQL 16   | `compta` | 5433                   | `sql/02_compta_postgres.sql`      |
| Paie          | PostgreSQL 16   | `paie`   | 5434                   | `sql/03_paie_postgres.sql`        |

Les ports 5433 et 5434 évitent le conflit avec le PostgreSQL du cours (journalisation), qui utilise déjà 5432. Le projet a sa propre base de journalisation, sur le port 5435.

## 1. Avant de commencer

### Ce qu'il faut sur la machine

- Docker avec Docker Compose v2 (`docker compose version` doit répondre).
- 4 Go de mémoire libre : SQL Server demande au moins 2 Go à lui seul.
- Environ 3 Go d'espace disque pour les images.

### Télécharger les images à l'avance

La connexion de la salle est lente. Si les images vous sont fournies sur clé USB, chargez-les avec :

```bash
docker load -i mssql-server-2022.tar
docker load -i postgres-16.tar
```

Pour préparer ces fichiers sur une machine bien connectée :

```bash
docker pull mcr.microsoft.com/mssql/server:2022-latest
docker pull postgres:16
docker save -o mssql-server-2022.tar mcr.microsoft.com/mssql/server:2022-latest
docker save -o postgres-16.tar postgres:16
```

### Mac avec puce Apple (M1 à M4)

L'image SQL Server n'existe qu'en x86-64. Dans Docker Desktop, activez « Use Rosetta for x86_64/amd64 emulation on Apple Silicon » (Settings, General). Le fichier `docker-compose.yml` force déjà `platform: linux/amd64`.

## 2. Arborescence

```
sources_calorvia/
├── docker-compose.yml
├── .env.template
├── docker/
│   ├── sqlserver/restore_erp.sh       restauration de l'ERP avec sqlcmd
│   └── postgres/00_create_role.sh     création du compte en lecture seule
├── sql/
│   ├── 01_erp_gespro_sqlserver.sql
│   ├── 02_compta_postgres.sql
│   └── 03_paie_postgres.sql
└── fiches_paie/AAAA-MM/*.pdf          fiches de paie (chemin stocké dans la base paie)
```

Gardez cette structure : le fichier `docker-compose.yml` monte les scripts avec des chemins relatifs (`./sql/...`).

## 3. Configuration

```bash
cp -n .env.template .env
```

Depuis la racine du projet. L'option `-n` n'écrase pas un `.env` existant : sans elle, une seconde copie remplace vos mots de passe par ceux du modèle, et les bases déjà créées ne les acceptent plus.

Ouvrez `.env` et changez les mots de passe :

| Variable                                 | Rôle                                                                                                                                                                        |
| ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `MSSQL_SA_PASSWORD`                    | Administrateur SQL Server (`sa`). Au moins 8 caractères avec trois des quatre catégories : majuscule, minuscule, chiffre, symbole. Sinon SQL Server refuse de démarrer. |
| `PG_ADMIN_USER`, `PG_ADMIN_PASSWORD` | Administrateur des deux PostgreSQL.                                                                                                                                          |
| `AGENT_RO_PASSWORD`                    | Mot de passe du compte `agent_ro`, créé dans les trois bases, en lecture seule. C'est ce compte que votre agent doit utiliser.                                           |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_URL` | Base de l'application (journal des requêtes), port 5435. Pas de `@ : /` dans le mot de passe : il est repris dans l'URL. Voir [docs/journal.md](docs/journal.md). |
| `MODELS_DIR` | Dossier des poids des modèles locaux (profil `models`), le même que pour calorvia_rag. Inutile si vous ne lancez pas les modèles. Voir [docs/modeles.md](docs/modeles.md). |

Le fichier `.env` ne doit jamais aller dans Git : ajoutez-le à votre `.gitignore`.

## 4. Démarrer

```bash
docker compose up -d
docker compose ps
```

Que se passe-t-il ?

1. Les deux PostgreSQL démarrent. Au premier démarrage seulement, ils exécutent les fichiers montés dans `/docker-entrypoint-initdb.d` : d'abord `00_create_role.sh` (création de `agent_ro`), puis le script SQL. Comptez une minute.
2. SQL Server démarre. Quand il répond (healthcheck), le conteneur `erp-restore` exécute le script avec `sqlcmd`, puis s'arrête. Comptez deux à trois minutes.

Suivre la restauration de l'ERP :

```bash
docker compose logs -f erp-restore
```

La dernière ligne doit être `GESPRO restored.` Le conteneur `calorvia-erp-restore` a ensuite le statut `Exited (0)` : c'est normal.

## 5. Vérifier

### SQL Server

`sqlcmd` est présent dans l'image SQL Server. Sans `-P`, il lit le mot de passe dans la variable `SQLCMDPASSWORD`, prise ici dans le `.env` : il ne s'affiche pas et n'entre pas dans l'historique du shell.

```bash
export SQLCMDPASSWORD=$(grep '^AGENT_RO_PASSWORD=' .env | cut -d= -f2-)
docker exec -it -e SQLCMDPASSWORD calorvia-erp /opt/mssql-tools18/bin/sqlcmd -S localhost -U agent_ro -C \
  -d GESPRO -Q "SELECT COUNT(*) AS factures FROM VTE_FACT"
```

`-e SQLCMDPASSWORD` transmet la variable au conteneur. L'option `-C` fait confiance au certificat auto-signé du serveur. Sans elle, la connexion échoue avec une erreur de certificat.

### PostgreSQL

```bash
docker exec -it calorvia-compta psql -U agent_ro -d compta -c "SELECT COUNT(*) FROM ecriture"
docker exec -it calorvia-paie psql -U agent_ro -d paie -c "SELECT COUNT(*) FROM timesheets"
```

### Résultats attendus

| Requête                                   | Résultat |
| ------------------------------------------ | --------- |
| `SELECT COUNT(*) FROM VTE_FACT` (GESPRO) | 10 185    |
| `SELECT COUNT(*) FROM ecriture` (compta) | 20 562    |
| `SELECT COUNT(*) FROM timesheets` (paie) | 156 223   |

### Le compte agent_ro est bien en lecture seule

Ces commandes doivent échouer :

```bash
docker exec -it calorvia-compta psql -U agent_ro -d compta -c "DELETE FROM budget"
# ERROR:  cannot execute DELETE in a read-only transaction

docker exec -it -e SQLCMDPASSWORD calorvia-erp /opt/mssql-tools18/bin/sqlcmd -S localhost -U agent_ro -C \
  -d GESPRO -Q "DELETE FROM PAR_CODE"
# The DELETE permission was denied on the object 'PAR_CODE'...
```

Dans la base `paie`, `agent_ro` ne peut pas lire les colonnes `national_number`, `iban` et `street_address` de la table `employees` : `SELECT * FROM employees` est refusé, il faut nommer les colonnes.

Il ne lit pas non plus la paie individuelle : `payslips`, `payslip_lines` et `salary_history` lui sont retirées par [docker/postgres/20_paie_individual_pay.sql](docker/postgres/20_paie_individual_pay.sql), qui s'exécute à la création de la base. Sur une base `paie` restaurée avant le 8 décembre 2026, il faut le lancer une fois ([détail](docs/lecture_seule.md)).

```bash
docker exec -it calorvia-paie psql -U agent_ro -d paie -c "SELECT COUNT(*) FROM payslips"
# ERROR:  permission denied for table payslips
```

## 6. Comment ça marche

### PostgreSQL : le dossier d'initialisation

L'image officielle `postgres` exécute, dans l'ordre alphabétique, les fichiers `*.sh`, `*.sql` et `*.sql.gz` présents dans `/docker-entrypoint-initdb.d`. Elle le fait une seule fois, quand le dossier de données est vide. D'où les préfixes `00_` et `10_` dans `docker-compose.yml` : le rôle doit exister avant que le script lui donne des droits.

Conséquence : si vous modifiez un script après le premier démarrage, rien ne se passe. Il faut supprimer le volume (pour le mot de passe d'`agent_ro`, il y a plus simple : [plus bas](#changer-le-mot-de-passe-dagent_ro)) :

```bash
docker compose down -v      # supprime les conteneurs ET les volumes (données perdues)
docker compose up -d
```

### SQL Server : pas de dossier d'initialisation

L'image SQL Server n'a pas d'équivalent de `docker-entrypoint-initdb.d`. On utilise donc un second conteneur, `erp-restore`, qui :

1. attend que le serveur réponde (`depends_on` avec `condition: service_healthy`) ;
2. vérifie dans `sys.databases` si `GESPRO` existe déjà ;
3. sinon, exécute le script :

```bash
sqlcmd -S erp-sqlserver -U sa -P "$MSSQL_SA_PASSWORD" -C -b -f 65001 \
       -v AGENT_RO_PASSWORD="$AGENT_RO_PASSWORD" -i /restore/01_erp_gespro_sqlserver.sql
```

| Option                       | Rôle                                                                                                                 |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `-C`                       | Accepter le certificat auto-signé.                                                                                   |
| `-b`                       | S'arrêter à la première erreur et renvoyer un code d'erreur.                                                       |
| `-f 65001`                 | Lire le fichier en UTF-8. Sans cette option, les accents sont abîmés (« SociÃ©tÃ© »).                         |
| `-v AGENT_RO_PASSWORD=...` | Remplacer `$(AGENT_RO_PASSWORD)` dans le script : le mot de passe n'est pas écrit dans le fichier SQL.             |
| `-i`                       | Fichier à exécuter. Les lignes `GO` séparent les lots d'instructions (c'est une commande de sqlcmd, pas du SQL). |

Pour restaurer à nouveau l'ERP sans toucher aux PostgreSQL :

```bash
FORCE_RESTORE=1 docker compose up erp-restore
```

Le script commence par supprimer la base `GESPRO` si elle existe, puis la recrée.

### Changer le mot de passe d'agent_ro

Les bases gardent le mot de passe donné à leur création. Pour le changer sans rien perdre, depuis la racine du projet :

**1. Le nouveau mot de passe dans le `.env`.** 32 lettres et chiffres tirés au hasard : rien à échapper dans le SQL, les URL ou le shell. Il n'est jamais affiché.

```bash
NOUVEAU=$(python3 -c "import secrets, string; a = string.ascii_letters + string.digits; print(''.join(secrets.choice(a) for _ in range(32)))")
sed -i "s/^AGENT_RO_PASSWORD=.*/AGENT_RO_PASSWORD=$NOUVEAU/" .env
unset NOUVEAU
```

**2. Le même dans les trois bases**, avec leurs comptes administrateurs. Le mot de passe passe par une variable d'environnement, jamais en clair sur la ligne de commande :

```bash
export P=$(grep '^AGENT_RO_PASSWORD=' .env | cut -d= -f2-)
for c in calorvia-compta calorvia-paie; do
  docker exec -i -e P $c sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v pw="$P"' <<'EOF'
SELECT format('ALTER ROLE agent_ro PASSWORD %L', :'pw') \gexec
EOF
done
docker exec -i -e P calorvia-erp sh -c '/opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -C -b -v P="$P" -i /dev/stdin' <<'EOF'
ALTER LOGIN [agent_ro] WITH PASSWORD = N'$(P)', CHECK_POLICY = OFF;
EOF
unset P
```

**3. Partout où il est recopié.** auto-ontology a le sien dans la variable `CONNECTION_STRINGS` de son propre `.env` : y remplacer le mot de passe des trois URL `agent_ro:…@`, puis redémarrer auto-ontology ([ontology/README.md](ontology/README.md)). Le serveur MCP, les tests et les scripts relisent le `.env` à chaque lancement : `uv run pytest --tb=short` vérifie les trois connexions.

## 7. Sans docker compose : les commandes à la main

Utile pour comprendre ce que fait Compose, ou pour restaurer dans un serveur existant. Les mots de passe sont ceux du `.env`, chargé d'abord dans le shell (`set -a` exporte chaque variable lue) :

```bash
set -a; . ./.env; set +a
```

### SQL Server

```bash
docker run -d --name erp -e ACCEPT_EULA=Y -e MSSQL_SA_PASSWORD \
  -p 1433:1433 --platform linux/amd64 mcr.microsoft.com/mssql/server:2022-latest

# attendre que le serveur soit prêt (environ 20 secondes), puis copier et exécuter le script
docker cp sql/01_erp_gespro_sqlserver.sql erp:/tmp/gespro.sql
docker exec -it erp /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -C -b -f 65001 \
  -v AGENT_RO_PASSWORD="$AGENT_RO_PASSWORD" -i /tmp/gespro.sql
```

`-e MSSQL_SA_PASSWORD`, sans valeur, reprend la variable du shell.

### PostgreSQL

```bash
docker run -d --name compta -e POSTGRES_USER="$PG_ADMIN_USER" -e POSTGRES_PASSWORD="$PG_ADMIN_PASSWORD" \
  -e POSTGRES_DB=compta -p 5433:5432 postgres:16

docker exec -i compta psql -U "$PG_ADMIN_USER" -d compta -c "CREATE ROLE agent_ro LOGIN PASSWORD '$AGENT_RO_PASSWORD'"
docker exec -i compta psql -U "$PG_ADMIN_USER" -d compta -v ON_ERROR_STOP=1 < sql/02_compta_postgres.sql
```

`-v ON_ERROR_STOP=1` arrête psql à la première erreur ; sans cette option, psql continue et affiche des dizaines d'erreurs en cascade. Si le rôle `agent_ro` n'existe pas, le script le crée sans mot de passe ; ajoutez-en un ensuite avec `ALTER ROLE agent_ro PASSWORD '...'`.

Le même script fonctionne dans un PostgreSQL installé localement (version 14 ou plus récente) : créez la base, le rôle, puis `psql -d compta -v ON_ERROR_STOP=1 -f sql/02_compta_postgres.sql`.

## 8. Se connecter depuis Python

```bash
uv add pymssql "psycopg[binary]" sqlalchemy
```

`pymssql` est plus simple à installer que `pyodbc`, qui demande le pilote ODBC de Microsoft.

```python
import os

import psycopg
import pymssql

erp = pymssql.connect(server="localhost", port=1433, user="agent_ro",
                      password=os.environ["AGENT_RO_PASSWORD"], database="GESPRO")
with erp.cursor(as_dict=True) as cur:
    cur.execute("SELECT TOP 5 CLI_CODE, CLI_NOM FROM CLI_CLIENT ORDER BY CLI_ID")
    print(cur.fetchall())

compta = psycopg.connect(host="localhost", port=5433, dbname="compta", user="agent_ro",
                         password=os.environ["AGENT_RO_PASSWORD"])
with compta.cursor() as cur:
    cur.execute("SELECT code_journal, COUNT(*) FROM ecriture GROUP BY 1")
    print(cur.fetchall())
```

Avec SQLAlchemy (pratique pour polars ou LangChain) :

```python
from sqlalchemy import create_engine

erp = create_engine("mssql+pymssql://agent_ro:MOT_DE_PASSE@localhost:1433/GESPRO")
compta = create_engine("postgresql+psycopg://agent_ro:MOT_DE_PASSE@localhost:5433/compta")
paie = create_engine("postgresql+psycopg://agent_ro:MOT_DE_PASSE@localhost:5434/paie")
```

Si le mot de passe contient des caractères spéciaux (`#`, `@`, `/`), encodez-le dans l'URL avec `urllib.parse.quote_plus`.

Pour un client graphique : DBeaver gère SQL Server et PostgreSQL. Pour SQL Server, cochez « Trust server certificate » dans les propriétés du pilote.

### Depuis un autre conteneur

Si votre agent tourne lui aussi dans Docker, `localhost` désigne le conteneur de l'agent. Utilisez le nom du service (`erp-sqlserver`, `compta-postgres`, `paie-postgres`) et le port interne (1433 ou 5432) en mettant l'agent sur le même réseau Compose, ou `host.docker.internal` avec les ports publiés.

Les ports ne sont publiés que sur la machine, jamais sur le réseau local : sur `127.0.0.1`, et, pour les sources et les modèles, aussi sur l'adresse de Docker (`docker0`, `172.17.0.1` par défaut). C'est l'adresse que prend `host.docker.internal` dans un conteneur lancé avec `extra_hosts: host.docker.internal:host-gateway`, comme ceux d'auto-ontology. Si `ip -4 addr show docker0` donne une autre adresse, mettez-la dans `DOCKER_GATEWAY_IP` du `.env`.

## 9. Les fiches de paie

La table `payslips` contient `pdf_path`, un chemin relatif comme `fiches_paie/2026-05/M10405_2026-05.pdf`. Les PDF ne sont pas dans la base : ils sont dans le dossier `fiches_paie` livré à côté. Si votre agent doit les lire ou les renvoyer, montez ce dossier en lecture seule dans son conteneur (`- ../fiches_paie:/data/fiches_paie:ro`). Avec la règle actuelle du projet, personne ne voit de paie individuelle : l'agent ne lit ni ces PDF ni la table `payslips`.

Ces fiches contiennent des données personnelles (fictives, mais traitez-les comme réelles).

## 10. Dépannage

| Symptôme                                                                                | Cause probable et solution                                                                                                                                                                                              |
| ---------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `calorvia-erp` redémarre en boucle                                                    | Mot de passe `sa` trop simple. Lisez `docker logs calorvia-erp`, changez `MSSQL_SA_PASSWORD`, puis `docker compose down -v`.                                                                                    |
| `erp-restore` : `Login failed for user 'sa'`                                         | Le mot de passe de `.env` a changé après la création du volume. `docker compose down -v`.                                                                                                                        |
| `erp-restore` : `'AGENT_RO_PASSWORD' scripting variable not defined`                 | Variable absente de `.env`.                                                                                                                                                                                           |
| `erp-restore` : `Incorrect syntax near ...` à la création du login                 | Le mot de passe `AGENT_RO_PASSWORD` contient une apostrophe : il est inséré tel quel dans le script SQL. Choisissez-en un autre.                                                                                    |
| `Login failed for user 'agent_ro'` sur SQL Server après un changement de mot de passe | Le login est créé une seule fois au niveau du serveur ; une nouvelle restauration ne change pas son mot de passe. `docker compose down -v` ou `ALTER LOGIN agent_ro WITH PASSWORD = '...'` avec le compte `sa`. |
| `exec format error` ou SQL Server très lent sur Mac                                   | Activer Rosetta dans Docker Desktop (voir section 1).                                                                                                                                                                   |
| `Bind for 127.0.0.1:1433 failed: port is already allocated`                            | Un autre SQL Server tourne. Changez le port publié, sur ses deux lignes (`"127.0.0.1:14330:1433"` et `"${DOCKER_GATEWAY_IP:-172.17.0.1}:14330:1433"`).                                                                                                                                                 |
| PostgreSQL vide ou sans `agent_ro`                                                     | Le volume existait déjà : les scripts d'initialisation n'ont pas été rejoués. `docker compose down -v`.                                                                                                          |
| Accents illisibles dans l'ERP                                                            | Script exécuté sans `-f 65001`. Restaurez à nouveau avec `FORCE_RESTORE=1`.                                                                                                                                      |
| `SSL Provider: certificate verify failed`                                              | Ajouter `-C` à sqlcmd, « Trust server certificate » dans DBeaver.                                                                                                                                                  |
| `permission denied for table employees`                                                | Normal pour `SELECT *` : nommez les colonnes autorisées.                                                                                                                                                             |
