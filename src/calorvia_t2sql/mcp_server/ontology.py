"""Ce que l'ontologie certifiée dit d'une table, lu dans l'export d'auto-ontology (ontology/export/).

L'export est figé par un commit : la fiche d'une table ne dépend pas d'auto-ontology à l'exécution.
"""
from functools import cache

import yaml

from calorvia_t2sql.config import settings

# Le nom de chaque source dans auto-ontology : celui de sa base de données.
DATABASES = {"erp": "GESPRO", "compta": "compta", "paie": "paie"}


@cache
def _model() -> dict:
    with open(settings.ontology_file, encoding="utf-8") as f:
        return yaml.load(f, Loader=yaml.CSafeLoader)   # 0,04 s, contre 0,3 s pour yaml.safe_load


@cache
def _tables() -> dict[tuple[str, str, str], dict]:
    """Les tables de l'export, par (base, schéma, table)."""
    return {
        (sc["database_name"], sc["name"], t["name"]): t
        for db in _model()["data_layer"]["databases"]
        for sc in db["schemas"]
        for t in sc["tables"]
    }


def table_ontology(source: str, schema: str, table: str) -> dict:
    """La description des colonnes, les termes qui représentent la table et leurs attributs SQL.

    Rien si l'ontologie est coupée (USE_ONTOLOGY=false) : la fiche ne garde que ce que dit la base.
    """
    found = _tables().get((DATABASES[source], schema, table)) if settings.use_ontology else None
    if found is None:
        return {"columns": {}, "terms": [], "sql_attributes": []}
    semantic = _model()["semantic_layer"]
    terms = [t for t in semantic["terms"] if found["id"] in t["represents"]]
    term_ids = {t["id"] for t in terms}
    return {
        "columns": {c["name"]: c["description"] for c in found["columns"] if c.get("description")},
        "terms": [{"name": t["name"], "description": t["description"]} for t in terms],
        "sql_attributes": [
            {"name": a["name"], "description": a["description"], "sql": a["sql"]}
            for kind in semantic["sql_attributes"].values()   # rangés par sorte : manual, sql, table...
            for a in kind or []
            if a["term_id"] in term_ids
        ],
    }
