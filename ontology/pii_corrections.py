"""Corrige les étiquettes PII posées par la détection d'auto-ontology, avant la compilation.

La détection (LLM local, sur les noms et types des colonnes) protège bien la paie individuelle,
mais étiquette aussi des données de l'entreprise : comptes du plan comptable, codes,
identifiants techniques. La compilation ne lirait aucune valeur de ces colonnes.
Règle suivie (docs/ontologie.md) :
  - garder l'étiquette sur ce qui identifie une personne ou un tiers (noms, IBAN, n° de TVA,
    adresses de rue, e-mails, initiales, matricules, employee_id, identifiants de connexion,
    références en texte libre) et sur les montants et heures individuels ;
  - la retirer des codes, des identifiants techniques de ligne, des comptes du plan comptable,
    des montants, dates et lieux (code postal, ville, pays) des ventes et des achats, et des
    données qui décrivent l'entreprise.

Le script passe par les fonctions d'auto-ontology (attach_tag, detach_tag), qui n'existent que
dans son conteneur. Lancé depuis le projet, il se relance donc lui-même dans le conteneur
auto-ontology, qui doit tourner. Sans --apply, il montre seulement ce qu'il ferait :
  python ontology/pii_corrections.py
  python ontology/pii_corrections.py --apply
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
    from sqlalchemy import select

    from auto_ontology.dal import schema as s
    from auto_ontology.dal.session import store
    from auto_ontology.dal.tags import (
        PII_TAG_NAME,
        TARGET_COLUMN,
        attach_tag,
        detach_tag,
        fetch_tags_map,
        get_tag_by_name,
    )
    from auto_ontology.semantic.pii_values import withhold_pii_column_values
except ModuleNotFoundError:
    # Hors du conteneur (le .venv du projet n'a pas auto_ontology) : on s'y relance.
    print(f"Exécution dans le conteneur {CONTAINER}...", file=sys.stderr)
    sys.exit(run_in_container())

# Colonnes à étiqueter PII : avec quantity, on recalcule le montant d'une ligne de paie.
ADD = {
    "paie": ["payslip_lines.rate", "payslip_lines.quantity"],
    # Transporteurs traités comme les clients et les fournisseurs : un indépendant est une personne.
    "GESPRO": ["LOG_TRANSP.TRP_NOM", "LOG_TRANSP.TRP_TVA"],
}

# Colonnes dont on retire l'étiquette.
REMOVE = {
    "compta": [
        # Plan comptable : indispensable pour le chiffre d'affaires et l'EBITDA
        "plan_comptable.numero_compte", "ligne_ecriture.numero_compte", "budget.numero_compte",
        "immobilisation.numero_compte", "taux_tva.numero_compte", "compte_bancaire.numero_compte",
        "tiers.compte_collectif",
        # Identifiants techniques
        "amortissement.id_amortissement", "amortissement.id_immo", "budget.id_budget",
        "ecriture.id_ecriture", "immobilisation.id_immo", "immobilisation.id_tiers_fournisseur",
        "mouvement_bancaire.id_mouvement", "mouvement_bancaire.id_ecriture",
        # Comptes bancaires et immobilisations de l'entreprise ; les salaires y sont virés par lots
        "compte_bancaire.code_banque", "compte_bancaire.libelle", "compte_bancaire.devise",
        "mouvement_bancaire.code_banque", "mouvement_bancaire.date_valeur", "mouvement_bancaire.montant",
        "immobilisation.code_immo",
    ],
    "paie": [
        # Organisation de l'entreprise
        "departments.name", "cost_centers.cost_center_code", "cost_centers.name",
        "work_sites.name", "work_sites.street", "work_sites.postal_code", "payslips.cost_center_code",
        # Barèmes et règles collectives
        "job_positions.salary_class", "salary_scales.salary_class", "salary_scales.min_monthly",
        "pay_elements.onss_subject", "pay_elements.taxable", "absence_types.paid_by_employer",
        # Calendrier et catégories (work_location : SITE ou TELE)
        "payroll_runs.payment_date", "timesheets.work_date", "timesheets.work_location",
        # Identifiants techniques de ligne (les clés sont déclarées dans la base)
        "contracts.contract_id", "payslips.payslip_id", "payslips.run_id", "payslips.contract_id",
        "payslip_lines.line_id", "payslip_lines.payslip_id", "salary_history.salary_id",
        "timesheets.timesheet_id",
    ],
    "GESPRO": [
        # Identifiants techniques (VDR_ID : des numéros de 1 à 13, sans nom)
        "ACH_CDE.AC_ID", "ACH_FACT.AC_ID", "ACH_RECEP.AC_ID",
        "ACH_CDE.FRN_ID", "ACH_FACT.FRN_ID", "FRN_FOURNISSEUR.FRN_ID",
        "CLI_CLIENT.CLI_ID", "ART_TARIF.CLI_ID", "VTE_CDE.CLI_ID", "VTE_FACT.CLI_ID",
        "VDR_VENDEUR.VDR_ID", "CLI_CLIENT.VDR_ID", "VTE_CDE.VDR_ID",
        "VTE_CDE.CDE_ID", "VTE_FACT.CDE_ID", "ART_NOMENC.NOM_ID", "LOG_TRANSP.TRP_ID",
        "VTE_FACT.FAC_ID_ORIG", "VTE_FACT_LIG.FL_ID", "ART_ARTICLE.FRN_ID_PRINC", "VTE_CDE_LIG.LIG_NO",
        # Numéros de documents (FAC_NUM : le lien vers ecriture.reference_externe en compta)
        "ACH_CDE.AC_NUM", "ACH_FACT.AF_NUM_FRN", "ACH_RECEP.REC_BL_FRN", "VTE_CDE.CDE_NUM",
        "VTE_FACT.FAC_NUM",
        # Montants et taux des ventes et des achats
        "ACH_FACT.AF_MT_TVA", "ACH_FACT.AF_MT_TTC", "CLI_CLIENT.CLI_PLAFOND", "VTE_CDE.CDE_MT_HT",
        "VTE_CDE_LIG.LIG_PU", "VTE_FACT.FAC_MT_TVA", "VTE_FACT.FAC_MT_TTC", "VTE_FACT.FAC_TX_TVA",
        "VTE_FACT_LIG.FL_MT_HT",
        # Dates
        "ACH_FACT.AF_DT_ECH", "ART_NOMENC.NOM_DT_DEB", "CLI_CLIENT.CLI_DT_CREA", "PRD_OF.OF_DT_DEB",
        # Codes et états (RL_LOT : numéros de lot, question 3)
        "CLI_CLIENT.CLI_CODE", "FRN_FOURNISSEUR.FRN_CODE", "ART_FAMILLE.FAM_CPT_ACHAT",
        "ACH_RECEP_LIG.RL_LOT", "VTE_CDE.CDE_STATUT", "FRN_FOURNISSEUR.FRN_COND_PAIE",
        "CLI_CLIENT.CLI_ACTIF", "FRN_FOURNISSEUR.FRN_ACTIF",
        # Lieux, utiles pour le chiffre d'affaires par pays
        "CLI_CLIENT.CLI_CP", "CLI_CLIENT.CLI_VILLE", "CLI_CLIENT.CLI_PAYS",
        "FRN_FOURNISSEUR.FRN_CP", "FRN_FOURNISSEUR.FRN_VILLE", "FRN_FOURNISSEUR.FRN_PAYS",
    ],
}

# Colonnes qui doivent rester étiquetées : le script vérifie seulement qu'elles le sont.
KEEP = {
    "compta": [
        "tiers.nom", "tiers.numero_tva", "tiers.iban", "mouvement_bancaire.contrepartie_nom",
        "mouvement_bancaire.contrepartie_iban", "compte_bancaire.iban", "ecriture.utilisateur",
    ],
    "paie": [
        "contracts.employee_id", "payslips.employee_id", "salary_history.employee_id",
        "timesheets.employee_id", "departments.head_employee_id",
        "payslips.gross_amount", "payslips.onss_employee", "payslips.taxable_amount",
        "payslips.withholding_tax", "payslips.net_amount", "payslips.employer_onss",
        "payslips.pdf_path", "payslip_lines.amount",
        "salary_history.monthly_gross", "salary_history.hourly_rate", "salary_history.valid_from",
        "timesheets.planned_hours", "timesheets.worked_hours", "timesheets.overtime_hours",
        "timesheets.absence_hours",
    ],
    "GESPRO": [
        "CLI_CLIENT.CLI_NOM", "CLI_CLIENT.CLI_TVA", "CLI_CLIENT.CLI_ADR",
        "FRN_FOURNISSEUR.FRN_NOM", "FRN_FOURNISSEUR.FRN_TVA", "FRN_FOURNISSEUR.FRN_ADR",
        # VDR_CODE : trois lettres, sans doute les initiales ; VDR_MATRICULE : employee_id de la paie
        "VDR_VENDEUR.VDR_CODE", "VDR_VENDEUR.VDR_NOM", "VDR_VENDEUR.VDR_PRENOM",
        "VDR_VENDEUR.VDR_MATRICULE", "VDR_VENDEUR.VDR_EMAIL",
        # Noms d'utilisateurs, et référence de commande en texte libre (nom de chantier possible)
        "STK_MVT.MVT_USER", "VTE_CDE.CDE_REF_CLI",
    ],
}


def column_ids() -> dict[tuple[str, str], str]:
    """{(base, "table.colonne"): id} pour toutes les colonnes du catalogue."""
    rows = store().query_read(
        select(s.catalog_database.c.name.label("db"), s.catalog_table.c.name.label("tbl"),
               s.catalog_column.c.name.label("col"), s.catalog_column.c.id)
        .join(s.catalog_schema, s.catalog_schema.c.database_id == s.catalog_database.c.id)
        .join(s.catalog_table, s.catalog_table.c.schema_id == s.catalog_schema.c.id)
        .join(s.catalog_column, s.catalog_column.c.table_id == s.catalog_table.c.id)
    )
    return {(r["db"], f'{r["tbl"]}.{r["col"]}'): r["id"] for r in rows}


def main(apply: bool) -> None:
    tag = get_tag_by_name(PII_TAG_NAME)
    if tag is None:
        sys.exit("Pas d'étiquette PII : la détection n'a pas encore tourné.")
    ids = column_ids()
    missing = [f"{db}.{c}" for group in (ADD, REMOVE, KEEP) for db, cols in group.items()
               for c in cols if (db, c) not in ids]
    if missing:
        sys.exit(f"Colonnes absentes du catalogue : {missing}")
    tagged = {cid for cid, tags in fetch_tags_map(TARGET_COLUMN, list(ids.values())).items()
              if any(t["name"] == PII_TAG_NAME for t in tags)}

    todo_add = [(db, c) for db, cols in ADD.items() for c in cols if ids[(db, c)] not in tagged]
    todo_remove = [(db, c) for db, cols in REMOVE.items() for c in cols if ids[(db, c)] in tagged]
    not_kept = [f"{db}.{c}" for db, cols in KEEP.items() for c in cols if ids[(db, c)] not in tagged]

    print(f"Étiquettes PII aujourd'hui : {len(tagged)}")
    print(f"À ajouter : {len(todo_add)}   à retirer : {len(todo_remove)}")
    if not_kept:
        print(f"ATTENTION, colonnes à garder qui ne sont pas étiquetées : {not_kept}")
    if not apply:
        for db, c in todo_add:
            print(f"  + {db}.{c}")
        for db, c in todo_remove:
            print(f"  - {db}.{c}")
        print("Rien n'est changé. Relancer avec --apply pour appliquer.")
        return

    for db, c in todo_add:
        attach_tag(tag_id=tag["id"], kind=TARGET_COLUMN, item_id=ids[(db, c)])
    for db, c in todo_remove:
        detach_tag(tag_id=tag["id"], kind=TARGET_COLUMN, item_id=ids[(db, c)])
    # Comme l'API après une étiquette ajoutée : efface les valeurs déjà copiées de ces colonnes.
    if todo_add:
        withhold_pii_column_values([ids[k] for k in todo_add])

    after = {cid for cid, tags in fetch_tags_map(TARGET_COLUMN, list(ids.values())).items()
             if any(t["name"] == PII_TAG_NAME for t in tags)}
    print(f"Appliqué. Étiquettes PII maintenant : {len(after)}")


if __name__ == "__main__":
    main(apply="--apply" in sys.argv)
