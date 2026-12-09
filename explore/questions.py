"""Les 12 questions de la présentation (section 5), avec la réponse attendue,
et Q9b et Q12b, les versions anonymes de Q9 et de Q12.

Lancer : uv run explore/questions.py
Les explications de chaque requête sont dans explore/notes.md.
"""
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

pw = quote_plus(os.environ["AGENT_RO_PASSWORD"])

erp = create_engine(f"mssql+pymssql://agent_ro:{pw}@localhost:1433/GESPRO")
compta = create_engine(f"postgresql+psycopg://agent_ro:{pw}@localhost:5433/compta")
paie = create_engine(f"postgresql+psycopg://agent_ro:{pw}@localhost:5434/paie")


def run(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).fetchall()


# Q1. CA net HT de mars 2026 (ERP) : les avoirs (FAC_TYPE = 'A') sont positifs, on les soustrait.
Q1 = """
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)
FROM VTE_FACT
WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'
"""

# Q2. Unités de produits finis (ART_TYPE = 'PF') facturées à Distrinergie de janvier à mai 2026 (ERP).
# On ne compte que les factures (FAC_TYPE = 'F') : les avoirs (270 unités) ne sont pas déduits.
Q2 = """
SELECT SUM(l.FL_QTE)
FROM VTE_FACT f
JOIN VTE_FACT_LIG l ON l.FAC_ID = f.FAC_ID
JOIN ART_ARTICLE a ON a.ART_ID = l.ART_ID
JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
WHERE c.CLI_NOM = N'Distrinergie SA'
  AND a.ART_TYPE = 'PF'
  AND f.FAC_TYPE = 'F'
  AND f.FAC_DT >= '2026-01-01' AND f.FAC_DT < '2026-06-01'
"""

# Q3. Réception (REC) et retour au fournisseur (RET) du lot V-2544 (ERP, mouvements de stock).
Q3 = """
SELECT MVT_TYPE, CAST(MVT_DT AS DATE), MVT_QTE, MVT_REF
FROM STK_MVT
WHERE MVT_LOT = 'V-2544' AND MVT_TYPE IN ('REC', 'RET')
ORDER BY MVT_DT
"""

# Q4. Réceptions de Kompra GmbH commentées début mars 2026 (ERP) : la palette manquante est dans le commentaire.
Q4 = """
SELECT r.REC_NUM, r.REC_DT, r.REC_COMMENT
FROM ACH_RECEP r
JOIN ACH_CDE c ON c.AC_ID = r.AC_ID
JOIN FRN_FOURNISSEUR f ON f.FRN_ID = c.FRN_ID
WHERE f.FRN_NOM = N'Kompra GmbH'
  AND r.REC_DT BETWEEN '2026-03-01' AND '2026-03-15'
  AND r.REC_COMMENT IS NOT NULL
ORDER BY r.REC_DT
"""

# Q5. Résultat net 2025 (compta) : produits - charges, sans l'écriture d'affectation du résultat.
Q5 = """
SELECT SUM(l.credit - l.debit)
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE e.date_ecriture BETWEEN '2025-01-01' AND '2025-12-31'
  AND LEFT(l.numero_compte, 1) IN ('6', '7')
  AND e.libelle NOT ILIKE 'Affectation%'
"""

# Q6. EBITDA de mars 2026 (compta) : produits (classe 7) et charges (classe 6), hors amortissements (630000),
# provisions (637000, 637100), charges financières (650000, 657000), impôt (670000) et affectation (693000).
# La marge se calcule sur le CA des comptes 700xxx et 705000.
Q6 = """
SELECT
  SUM(CASE WHEN LEFT(l.numero_compte, 1) = '7'
             OR (LEFT(l.numero_compte, 1) = '6'
                 AND l.numero_compte NOT IN ('630000', '637000', '637100', '650000', '657000', '670000', '693000'))
           THEN l.credit - l.debit END) AS ebitda,
  SUM(CASE WHEN LEFT(l.numero_compte, 3) IN ('700', '705') THEN l.credit - l.debit END) AS ca
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE e.date_ecriture BETWEEN '2026-03-01' AND '2026-03-31'
"""

# Q7. Amortissements comptabilisés en 2025 (compta) : même total dans la table amortissement
# et sur le compte 630000 du grand livre.
Q7 = """
SELECT SUM(montant) FROM amortissement WHERE code_periode LIKE '2025-%'
"""
Q7_GRAND_LIVRE = """
SELECT SUM(l.debit - l.credit)
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE l.numero_compte = '630000'
  AND e.date_ecriture BETWEEN '2025-01-01' AND '2025-12-31'
"""

# Q8. Effectif sous contrat au 31/05/2026 par site (paie) : le site vient du département.
Q8 = """
SELECT d.site_code, COUNT(DISTINCT c.employee_id)
FROM contracts c
JOIN departments d ON d.department_code = c.department_code
WHERE c.start_date <= '2026-05-31'
  AND (c.end_date IS NULL OR c.end_date >= '2026-05-31')
GROUP BY d.site_code
ORDER BY d.site_code
"""

# Q9. Absence pour accident du travail (code ACC) à Gand (GENT) en novembre 2025 (paie).
Q9 = """
SELECT t.employee_id, COUNT(*), MIN(t.work_date), MAX(t.work_date)
FROM timesheets t
JOIN contracts c ON c.employee_id = t.employee_id
                AND c.start_date <= t.work_date
                AND (c.end_date IS NULL OR c.end_date >= t.work_date)
JOIN departments d ON d.department_code = c.department_code
WHERE t.absence_code = 'ACC'
  AND d.site_code = 'GENT'
  AND t.work_date BETWEEN '2025-11-01' AND '2025-11-30'
GROUP BY t.employee_id
"""

# Q9b. Version anonyme de Q9 : les jours d'absence pour maladie de novembre 2025, par la vue
# absence_monthly_totals (au moins 5 personnes par ligne). MAL (salaire garanti) et MAL_MUT (mutuelle)
# s'additionnent en jours, pas en personnes : une même personne peut avoir les deux codes.
Q9B = """
SELECT absence_code, people, absence_days
FROM absence_monthly_totals
WHERE period_month = '2025-11-01' AND absence_code IN ('MAL', 'MAL_MUT')
ORDER BY absence_code
"""

# Q10. Jours de télétravail (work_location = 'TELE') en avril et mai 2026 (paie).
Q10 = """
SELECT to_char(work_date, 'YYYY-MM'), COUNT(*)
FROM timesheets
WHERE work_location = 'TELE'
  AND work_date >= '2026-04-01' AND work_date < '2026-06-01'
GROUP BY 1
ORDER BY 1
"""

# Q11. CA de mai 2026 : ERP (factures - avoirs) contre compta (journal VEN, comptes de produits).
Q11_ERP = """
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)
FROM VTE_FACT
WHERE FAC_DT >= '2026-05-01' AND FAC_DT < '2026-06-01'
"""
Q11_COMPTA = """
SELECT SUM(l.credit - l.debit)
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE e.code_journal = 'VEN'
  AND e.date_ecriture BETWEEN '2026-05-01' AND '2026-05-31'
  AND LEFT(l.numero_compte, 1) = '7'
"""
# Explication de l'écart : documents ERP pas encore transférés en compta (FAC_STATUT = 'EMISE').
Q11_NON_TRANSFERE = """
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)
FROM VTE_FACT
WHERE FAC_DT >= '2026-05-01' AND FAC_DT < '2026-06-01' AND FAC_STATUT = 'EMISE'
"""

# Q12. Commission de Joris Claes sur la paie de mars 2026 (paie) et sa base (ERP).
# Lien ERP-paie : employee_id = 'M' || VDR_MATRICULE. La commission porte sur les ventes du mois précédent.
Q12_PAIE = """
SELECT l.amount, l.quantity, l.rate
FROM payslips p
JOIN payslip_lines l ON l.payslip_id = p.payslip_id
JOIN payroll_runs r ON r.run_id = p.run_id
WHERE p.employee_id = (SELECT employee_id FROM employees WHERE last_name = 'Claes' AND first_name = 'Joris')
  AND r.run_type = 'MENSUEL'
  AND r.period_month = '2026-03-01'
  AND l.element_code = 'COMMISSION'
"""
Q12_ERP = """
SELECT SUM(CASE WHEN f.FAC_TYPE = 'A' THEN -f.FAC_MT_HT ELSE f.FAC_MT_HT END)
FROM VTE_FACT f
JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
JOIN VDR_VENDEUR v ON v.VDR_ID = c.VDR_ID
WHERE v.VDR_NOM = N'CLAES' AND v.VDR_PRENOM = N'Joris'
  AND f.FAC_DT >= '2026-02-01' AND f.FAC_DT < '2026-03-01'
"""

# Q12b. Version anonyme de Q12 : le total des commissions de la paie de mars 2026, par la vue
# commission_monthly_totals (au moins 5 commerciaux par ligne), et sa base dans l'ERP :
# les factures de février des clients des commerciaux qui ont un matricule, avoirs NON déduits.
Q12B_PAIE = """
SELECT salespeople, commission_base, commission_amount, rate_pct
FROM commission_monthly_totals
WHERE period_month = '2026-03-01'
"""
Q12B_ERP = """
SELECT SUM(f.FAC_MT_HT)
FROM VTE_FACT f
JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
JOIN VDR_VENDEUR v ON v.VDR_ID = c.VDR_ID
WHERE f.FAC_TYPE = 'F' AND v.VDR_MATRICULE IS NOT NULL
  AND f.FAC_DT >= '2026-02-01' AND f.FAC_DT < '2026-03-01'
"""


def verdict(label, obtenu, attendu):
    print(f"{label:<5}: {obtenu} | attendu {attendu} -> {'OK' if obtenu == attendu else 'ECART'}")


if __name__ == "__main__":
    verdict("Q1", run(erp, Q1)[0][0], Decimal("13599646.63"))
    verdict("Q2", run(erp, Q2)[0][0], Decimal("1230.00"))

    q3 = [(t, d, q) for t, d, q, _ in run(erp, Q3)]
    verdict("Q3", q3, [("REC", date(2025, 11, 19), Decimal("600")),
                       ("RET", date(2025, 12, 3), Decimal("-386"))])

    q4 = run(erp, Q4)
    verdict("Q4", (q4[0][1], "20 compresseurs" in q4[0][2], q4[1][1]),
            (date(2026, 3, 3), True, date(2026, 3, 10)))

    verdict("Q5", run(compta, Q5)[0][0], Decimal("5412000.00"))

    ebitda, ca = run(compta, Q6)[0]
    verdict("Q6", (ebitda, round(ebitda / ca * 100, 1)), (Decimal("1278366.78"), Decimal("9.4")))

    verdict("Q7", run(compta, Q7)[0][0], Decimal("3310589.37"))
    verdict("Q7 GL", run(compta, Q7_GRAND_LIVRE)[0][0], Decimal("3310589.37"))

    verdict("Q8", {s: n for s, n in run(paie, Q8)},
            {"GENT": 190, "HERSTAL": 6, "NAMUR": 126, "SENEFFE": 287})

    # Q9 lit le motif d'une absence (accident du travail) : une donnée de santé, que agent_ro ne lit
    # plus depuis le 9 décembre 2026 (docs/lecture_seule.md). Le refus est la réponse attendue.
    try:
        run(paie, Q9)
        print("Q9   : motif d'absence lu -> ECART (agent_ro ne doit pas le lire)")
    except ProgrammingError as e:
        if "permission denied for table timesheets" not in str(e):
            raise
        print("Q9   : motif d'absence refusé à agent_ro -> OK")

    verdict("Q9b", [tuple(r) for r in run(paie, Q9B)], [("MAL", 108, 440), ("MAL_MUT", 5, 81)])

    verdict("Q10", {m: n for m, n in run(paie, Q10)}, {"2026-04": 292, "2026-05": 531})

    q11_erp = run(erp, Q11_ERP)[0][0]
    q11_compta = run(compta, Q11_COMPTA)[0][0]
    verdict("Q11", (q11_erp, q11_compta), (Decimal("11299581.08"), Decimal("10947075.29")))
    print("      écart", q11_erp - q11_compta,
          "| documents ERP non transférés (EMISE)", run(erp, Q11_NON_TRANSFERE)[0][0])

    # Q12 lit une fiche de paie : personne ne voit de paie individuelle, agent_ro n'y a plus
    # accès depuis le 8 décembre 2026 (docs/lecture_seule.md). Le refus est la réponse attendue.
    try:
        run(paie, Q12_PAIE)
        print("Q12  : fiche de paie lue -> ECART (agent_ro ne doit pas la lire)")
    except ProgrammingError as e:
        if "permission denied for table payslips" not in str(e):
            raise
        print("Q12  : fiche de paie refusée à agent_ro -> OK")

    nb, base, commission, taux = run(paie, Q12B_PAIE)[0]
    verdict("Q12b", (nb, base, commission, taux, run(erp, Q12B_ERP)[0][0]),
            (9, Decimal("10965753.99"), Decimal("10965.74"), Decimal("0.1000"), Decimal("10965753.99")))
