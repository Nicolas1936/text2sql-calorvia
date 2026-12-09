-- Nobody sees individual pay (project rule, 8 December 2026): the agent's read-only login loses the
-- tables that give one person's pay. Runs after 10_paie.sql (docker-entrypoint-initdb.d, first start
-- only); on a paie database that already exists, run it once by hand (docs/lecture_seule.md).
--   payslips:        gross, net and tax of each payslip
--   payslip_lines:   each line of a payslip (base salary, commission...)
--   salary_history:  the monthly salary of each person
-- A pay total, if one is needed later, will need a view of its own.
REVOKE SELECT ON payslips, payslip_lines, salary_history FROM agent_ro;
