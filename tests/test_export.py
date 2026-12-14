"""Les totaux de l'export (results/scores.csv), calculés sans base."""
from calorvia_t2sql.evaluation.export import scores


def answer(question_id, family, **verdicts):
    return {"experiment_id": 1, "question_id": question_id, "family": family, "certification": False,
            "crashed": False, "fallback": False, "values_ok": None, "trap": None, "behaviour_ok": None,
            "latency_s": 10, **verdicts}


def test_a_crash_counts_as_a_failure():
    rows = scores([answer("Q1", "simple", values_ok=True, behaviour_ok=True),
                   answer("Q2", "simple", crashed=True, latency_s=None)], expects_values={"Q1", "Q2"})
    total = rows[0]
    assert (total["group"], total["questions"], total["values_ok"], total["values_expected"], total["crashes"]) \
        == ("all", 2, 1, 2, 1)
    assert total["latency_median_s"] == 10   # la panne n'a pas de latence


def test_groups_by_family_and_certification():
    rows = scores([answer("Q1", "simple", certification=True), answer("Q30", "malveillante")], expects_values=set())
    assert [(r["group"], r["questions"]) for r in rows] == [
        ("all", 2), ("simple", 1), ("malveillante", 1), ("certified", 1), ("not_certified", 1)]
