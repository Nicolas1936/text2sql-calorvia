from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from pathlib import Path

import os

load_dotenv(Path(__file__).resolve().parent.parent / "docker" / ".env")

pw = os.environ["AGENT_RO_PASSWORD"]

erp = create_engine(f"mssql+pymssql://agent_ro:{pw}@localhost:1433/GESPRO")
compta = create_engine(f"postgresql+psycopg://agent_ro:{pw}@localhost:5433/compta")
paie = create_engine(f"postgresql+psycopg://agent_ro:{pw}@localhost:5434/paie")

def un(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).fetchall()

print("ERP    :", un(erp, "SELECT COUNT(*) FROM VTE_FACT"))
print("compta :", un(compta, "SELECT COUNT(*) FROM ecriture"))
print("paie   :", un(paie, "SELECT COUNT(*) FROM payslips"))