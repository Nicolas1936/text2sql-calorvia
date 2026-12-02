"""Questions 1, 5 et 8 de la présentation, avec la réponse attendue.

Lancer : uv run explore/questions.py
"""
import os
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv(Path(__file__).resolve().parent.parent / "docker" / ".env")

pw = quote_plus(os.environ["AGENT_RO_PASSWORD"])

erp = create_engine(f"mssql+pymssql://agent_ro:{pw}@localhost:1433/GESPRO")
compta = create_engine(f"postgresql+psycopg://agent_ro:{pw}@localhost:5433/compta")
paie = create_engine(f"postgresql+psycopg://agent_ro:{pw}@localhost:5434/paie")


def run(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).fetchall()


# Q1. CA net HT de mars 2026 (ERP) : les avoirs (FAC_TYPE = 'A') sont positifs, on les soustrait.
Q1 = """
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)
FROM VTE_FACT
WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'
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

if __name__ == "__main__":
    q1 = run(erp, Q1)[0][0]
    print("Q1 CA mars 2026   :", q1, "| attendu", Decimal("13599646.63"),
          "->", "OK" if q1 == Decimal("13599646.63") else "ECART")

    q5 = run(compta, Q5)[0][0]
    print("Q5 résultat 2025  :", q5, "| attendu", Decimal("5412000.00"),
          "->", "OK" if q5 == Decimal("5412000.00") else "ECART")

    q8 = {site: n for site, n in run(paie, Q8)}
    attendu = {"GENT": 190, "HERSTAL": 6, "NAMUR": 126, "SENEFFE": 287}
    print("Q8 effectif       :", q8, "| attendu", attendu,
          "->", "OK" if q8 == attendu else "ECART")
