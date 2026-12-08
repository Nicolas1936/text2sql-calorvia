"""Recopie les commentaires des bases (COMMENT ON) dans le catalogue d'auto-ontology, avant la compilation.

auto-ontology ne lit pas les commentaires : son catalogue n'a aucune description. Or compta commente
ses 14 tables et ses 103 colonnes, avec des règles métier (« seule FINAL est approuvée »), et paie
commente ses tables. La compilation garde une description existante et s'en sert dans ses requêtes
au LLM ; elle n'écrit que celles qui manquent. La lecture quotidienne des sources ne touche pas
aux descriptions.

Le script n'écrit que dans les descriptions vides, et ne les marque pas certifiées : ce sont les
commentaires de la base, pas une relecture humaine. Il lit les commentaires avec les adresses de
CONNECTION_STRINGS (compte agent_ro), dans le conteneur auto-ontology, où il se relance tout seul.
Sans --apply, il montre seulement ce qu'il ferait :
  python ontology/import_comments.py
  python ontology/import_comments.py --apply
"""

import subprocess
import sys
from pathlib import Path

CONTAINER = "auto-ontology"


def run_in_container() -> int:
    """Relance ce fichier dans le conteneur : docker exec -i auto-ontology python - [arguments]."""
    try:
        with Path(__file__).open("rb") as script:
            return subprocess.run(["docker", "exec", "-i", CONTAINER, "python", "-", *sys.argv[1:]],
                                  stdin=script).returncode
    except FileNotFoundError:
        sys.exit("docker introuvable : ce script a besoin du conteneur auto-ontology.")


try:
    import os
    from urllib.parse import urlparse

    import psycopg
    from sqlalchemy import func, select, update

    from auto_ontology.connectors.registry import parse_connection_strings
    from auto_ontology.dal import schema as s
    from auto_ontology.dal.datasources import store_column_descriptions
    from auto_ontology.dal.session import store
except ModuleNotFoundError:
    # Hors du conteneur (le .venv du projet n'a pas auto_ontology) : on s'y relance.
    print(f"Exécution dans le conteneur {CONTAINER}...", file=sys.stderr)
    sys.exit(run_in_container())

TABLE_COMMENTS = """
    SELECT n.nspname, c.relname, obj_description(c.oid, 'pg_class')
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND obj_description(c.oid, 'pg_class') IS NOT NULL
"""
COLUMN_COMMENTS = """
    SELECT n.nspname, c.relname, a.attname, col_description(c.oid, a.attnum)
    FROM pg_attribute a
    JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND a.attnum > 0 AND NOT a.attisdropped
      AND col_description(c.oid, a.attnum) IS NOT NULL
"""


def source_comments() -> dict[str, tuple[dict, dict]]:
    """{base: ({(schéma, table): commentaire}, {(schéma, table, colonne): commentaire})}."""
    result = {}
    for url in parse_connection_strings(os.environ.get("CONNECTION_STRINGS", "")):
        if not url.startswith(("postgresql://", "postgres://")):
            continue  # les commentaires ne sont lus que dans PostgreSQL
        database = urlparse(url).path.lstrip("/")
        with psycopg.connect(url, connect_timeout=5) as conn:
            tables = {(sch, tbl): text for sch, tbl, text in conn.execute(TABLE_COMMENTS)}
            columns = {(sch, tbl, col): text for sch, tbl, col, text in conn.execute(COLUMN_COMMENTS)}
        result[database] = (tables, columns)
    return result


def catalog(database: str) -> tuple[dict, dict]:
    """Les tables et colonnes du catalogue pour une base, avec leur id et leur description."""
    rows = store().query_read(
        select(s.catalog_schema.c.name.label("sch"), s.catalog_table.c.name.label("tbl"),
               s.catalog_table.c.id.label("table_id"), s.catalog_table.c.description.label("table_desc"),
               s.catalog_column.c.name.label("col"), s.catalog_column.c.description.label("col_desc"))
        .select_from(s.catalog_database)
        .join(s.catalog_schema, s.catalog_schema.c.database_id == s.catalog_database.c.id)
        .join(s.catalog_table, s.catalog_table.c.schema_id == s.catalog_schema.c.id)
        .join(s.catalog_column, s.catalog_column.c.table_id == s.catalog_table.c.id)
        .where(s.catalog_database.c.name == database)
    )
    tables = {(r["sch"], r["tbl"]): (r["table_id"], r["table_desc"]) for r in rows}
    columns = {(r["sch"], r["tbl"], r["col"]): (r["table_id"], r["col_desc"]) for r in rows}
    return tables, columns


def blank(description: str | None, name: str) -> bool:
    """Vide, ou qui répète seulement le nom : la même règle que store_column_descriptions."""
    text = (description or "").strip()
    return text == "" or text.lower() == name.lower()


def main(apply: bool) -> None:
    for database, (table_comments, column_comments) in source_comments().items():
        tables, columns = catalog(database)
        todo_tables = {key: text for key, text in table_comments.items()
                       if key in tables and blank(tables[key][1], key[1])}
        todo_columns = {key: text for key, text in column_comments.items()
                        if key in columns and blank(columns[key][1], key[2])}
        absent = sorted(".".join(key) for key in table_comments if key not in tables)
        print(f"{database} : {len(todo_tables)} tables et {len(todo_columns)} colonnes à décrire "
              f"(commentaires dans la base : {len(table_comments)} tables, {len(column_comments)} colonnes)")
        if absent:
            print(f"  tables commentées absentes du catalogue : {', '.join(absent)}")
        if not apply:
            for (sch, tbl), text in sorted(todo_tables.items()):
                print(f"  {tbl} : {text}")
            for (sch, tbl, col), text in sorted(todo_columns.items())[:5]:
                print(f"  {tbl}.{col} : {text}")
            if len(todo_columns) > 5:
                print(f"  ... et {len(todo_columns) - 5} autres colonnes")
            continue

        for key, text in todo_tables.items():
            store().query_write(
                update(s.catalog_table)
                .where(s.catalog_table.c.id == tables[key][0],
                       s.catalog_table.c.description_certified.is_(False),
                       func.trim(func.coalesce(s.catalog_table.c.description, "")) == "")
                .values(description=text, description_certified=False)
            )
        by_table: dict[str, dict[str, str]] = {}
        for (sch, tbl, col), text in todo_columns.items():
            by_table.setdefault(columns[(sch, tbl, col)][0], {})[col] = text
        written = sum(len(store_column_descriptions(table_id, texts)) for table_id, texts in by_table.items())
        print(f"  appliqué : {len(todo_tables)} tables, {written} colonnes")

    if not apply:
        print("Rien n'est changé. Relancer avec --apply pour appliquer.")


if __name__ == "__main__":
    main(apply="--apply" in sys.argv)
