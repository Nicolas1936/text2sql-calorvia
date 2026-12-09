-- Health absences only as totals (project rule, 9 December 2026): a day of sickness (MAL, MAL_MUT) or of
-- work accident (ACC) is health data (GDPR, article 9). agent_ro no longer reads timesheets.absence_code,
-- only the monthly totals of absence_monthly_totals, over at least 5 people. Runs after
-- 30_commission_totals.sql (docker-entrypoint-initdb.d, first start only); on a paie database that
-- already exists, run it once by hand (docs/lecture_seule.md).

-- PostgreSQL cannot take one column back from a grant on the whole table: the table is revoked, then
-- every other column is granted again. absence_hours stays readable: it says how long, not why.
REVOKE SELECT ON timesheets FROM agent_ro;
GRANT SELECT (timesheet_id, employee_id, work_date, planned_hours, worked_hours, overtime_hours,
              absence_hours, work_location, shift, validated) ON timesheets TO agent_ro;

--   One row per month and absence code, for the whole company. No site: site rows next to company rows
--   would let one subtract them and find a small group.
--   security_barrier and HAVING: as in commission_monthly_totals.
CREATE VIEW absence_monthly_totals WITH (security_barrier) AS
SELECT date_trunc('month', work_date)::date AS period_month,
       absence_code,
       COUNT(DISTINCT employee_id)          AS people,
       COUNT(*)                             AS absence_days,
       SUM(absence_hours)                   AS absence_hours
FROM timesheets
WHERE absence_code IS NOT NULL
GROUP BY 1, 2
HAVING COUNT(DISTINCT employee_id) >= 5;

COMMENT ON VIEW absence_monthly_totals IS 'Total mensuel des absences par motif, pour toute l''entreprise, sans détail par personne : une ligne par mois et par code d''absence, seulement si au moins 5 personnes sont absentes avec ce code ce mois-là';
COMMENT ON COLUMN absence_monthly_totals.period_month IS 'Mois des absences (premier jour du mois)';
COMMENT ON COLUMN absence_monthly_totals.absence_code IS 'Motif de l''absence, libellé dans absence_types (MAL = maladie, CONG = congé annuel…)';
COMMENT ON COLUMN absence_monthly_totals.people IS 'Nombre de personnes absentes avec ce code ce mois-là (au moins 5)';
COMMENT ON COLUMN absence_monthly_totals.absence_days IS 'Nombre de jours d''absence, entiers ou partiels';
COMMENT ON COLUMN absence_monthly_totals.absence_hours IS 'Total des heures d''absence';

GRANT SELECT ON absence_monthly_totals TO agent_ro;
