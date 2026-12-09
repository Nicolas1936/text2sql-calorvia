-- Pay totals that show no one's pay (project rule, 9 December 2026): agent_ro cannot read payslips or
-- payslip_lines (20_paie_individual_pay.sql), but reads the commissions of a month as one total over at
-- least 5 salespeople. Runs after 20_individual_pay.sql (docker-entrypoint-initdb.d, first start only);
-- on a paie database that already exists, run it once by hand (docs/lecture_seule.md).
--   The view reads the pay tables with its owner's rights, not agent_ro's.
--   security_barrier: a condition written against the view is never run on the individual lines
--   before they are grouped, so it cannot leak one of them.
--   HAVING: a month with fewer than 5 salespeople is left out, since its total would be close to one pay.
CREATE VIEW commission_monthly_totals WITH (security_barrier) AS
SELECT r.period_month,
       COUNT(DISTINCT p.employee_id) AS salespeople,
       SUM(l.quantity)               AS commission_base,
       SUM(l.amount)                 AS commission_amount,
       CASE WHEN MIN(l.rate) = MAX(l.rate) THEN MIN(l.rate) END AS rate_pct
FROM payslip_lines l
JOIN payslips p     ON p.payslip_id = l.payslip_id
JOIN payroll_runs r ON r.run_id = p.run_id
WHERE l.element_code = 'COMMISSION'
GROUP BY r.period_month
HAVING COUNT(DISTINCT p.employee_id) >= 5;

COMMENT ON VIEW commission_monthly_totals IS 'Total mensuel des commissions des commerciaux, sans montant individuel : une ligne par mois de paie, seulement si au moins 5 commerciaux en reçoivent une';
COMMENT ON COLUMN commission_monthly_totals.period_month IS 'Mois de la paie (premier jour du mois). La commission porte sur les ventes du mois précédent';
COMMENT ON COLUMN commission_monthly_totals.salespeople IS 'Nombre de commerciaux qui reçoivent une commission ce mois-là (au moins 5)';
COMMENT ON COLUMN commission_monthly_totals.commission_base IS 'Total des bases de commission : les ventes facturées HT du mois précédent retenues par la paie (EUR)';
COMMENT ON COLUMN commission_monthly_totals.commission_amount IS 'Total des commissions versées ce mois-là (EUR)';
COMMENT ON COLUMN commission_monthly_totals.rate_pct IS 'Taux de commission en pour cent (0.1 = 0,1 %), le même pour tous ; vide si les taux diffèrent';

GRANT SELECT ON commission_monthly_totals TO agent_ro;
