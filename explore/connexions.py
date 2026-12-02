import os

import psycopg
import pymssql

from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parent.parent / "docker" / ".env")

pw = os.environ["AGENT_RO_PASSWORD"]

erp = pymssql.connect(server="localhost", port=1433, user="agent_ro",
                      password=pw, database="GESPRO")
compta = psycopg.connect(host="localhost", port=5433, dbname="compta",
                         user="agent_ro", password=pw)
paie = psycopg.connect(host="localhost", port=5434, dbname="paie",
                       user="agent_ro", password=pw)

def un(conn, sql):
    cur = conn.cursor()
    cur.execute(sql)
    return cur.fetchall()

print("ERP    :", un(erp, "SELECT COUNT(*) FROM VTE_FACT"))
print("compta :", un(compta, "SELECT COUNT(*) FROM ecriture"))
print("paie   :", un(paie, "SELECT COUNT(*) FROM payslips"))