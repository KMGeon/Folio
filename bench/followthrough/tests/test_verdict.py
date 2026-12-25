import unittest

from ft.runner import AGENTS, METHODS
from ft.tasks import TASKS
from ft.verdict import verdict

NAMES = list(TASKS)  # crash 가 마지막


def rows(done, ratio=None, rounds=1, dropped=None, judges=0, fail_first=True):
    """done = {에이전트: (A, B, C 완료 수)}. ratio = {에이전트: C÷B}. 완료 수는 회차를 통틀어 센다."""
    out = []
    for a in AGENTS:
        rs = 1 if a == dropped else rounds
        cells = [(r, t) for r in range(1, rs + 1) for t in NAMES]
        # crash 를 뺀 계산도 같은 쪽이 나오게, 떨어지는 칸은 crash 가 아닌 것부터 쓴다
        order = sorted(cells, key=lambda c: (c[1] == "crash") != fail_first)
        for m, k in zip(METHODS, done[a], strict=True):
            passed = set(order[:k])
            for r, t in cells:
                tok = round(10_000 * (ratio or {}).get(a, 1.0)) if m == "C" else 10_000
                out.append({"run_id": f"{r}-{t}-{a}-{m}", "round": r, "task": t, "kind": TASKS[t].kind, "agent": a, "method": m, "passed": (r, t) in passed,
                            "tokens": {"total": tok}, "unmetered_judge_calls": judges if m == "B" and a == "hermes" else 0})
    return out


def both(a, b, c):
    return {"macmini": (a, b, c), "hermes": (a, b, c)}


class StopRulesTest(unittest.TestCase):
    def d(self, *a, **k):
        return verdict(rows(*a, **k), "round1")["decision"]

    def test_easy_tasks_are_changed(self):
        self.assertEqual(self.d(both(4, 4, 4)), "change_tasks")
        self.assertEqual(self.d(both(5, 4, 4)), "change_tasks")
        self.assertEqual(self.d(both(3, 4, 4)), "expand")

    def test_one_fewer_per_agent_but_two_in_total_stops(self):
        self.assertEqual(self.d(both(1, 4, 3)), "stop")

    def test_one_fewer_in_total_expands(self):
        self.assertEqual(self.d({"macmini": (1, 4, 3), "hermes": (1, 4, 4)}), "expand")

    def test_only_one_agent_loses_by_count(self):
        self.assertEqual(self.d({"macmini": (1, 4, 4), "hermes": (1, 4, 2)}), "expand_except:hermes")

    def test_only_one_agent_loses_by_tokens(self):
        self.assertEqual(self.d(both(1, 4, 4), {"macmini": 2.01}), "expand_except:macmini")
        self.assertEqual(self.d(both(1, 4, 4), {"macmini": 2.0}), "expand")

    def test_both_lose(self):
        self.assertEqual(self.d(both(1, 4, 2)), "stop")
        self.assertEqual(self.d(both(1, 4, 4), {"macmini": 2.5, "hermes": 2.5}), "stop")

    def test_missing_or_zero_token_run_is_incomplete(self):
        r = rows(both(1, 4, 4))
        self.assertEqual(verdict(r[1:], "round1")["decision"], "incomplete")
        self.assertEqual(verdict([*r, r[0]], "round1")["decision"], "incomplete")
        r[0]["tokens"]["total"] = 0
        self.assertEqual(verdict(r, "round1")["decision"], "incomplete")
        self.assertEqual(verdict(rows(both(1, 4, 4)), "final")["decision"], "incomplete")


class PassLineTest(unittest.TestCase):
    def d(self, *a, **k):
        return verdict(rows(*a, rounds=3, **k), "final", k.get("dropped"))["decision"]

    def test_similar_completion_and_cheap_enough(self):
        self.assertEqual(self.d(both(5, 14, 14), {"macmini": 1.5, "hermes": 1.5}), "build")

    def test_both_too_expensive(self):
        self.assertEqual(self.d(both(5, 14, 14), {"macmini": 1.51, "hermes": 1.51}), "do_not_build")

    def test_one_agent_too_expensive(self):
        self.assertEqual(self.d(both(5, 14, 14), {"hermes": 1.51}), "build_except:hermes")

    def test_one_agent_much_worse(self):
        self.assertEqual(self.d({"macmini": (5, 14, 14), "hermes": (5, 14, 10)}), "build_except:hermes")

    def test_same_as_doing_nothing_is_undetermined(self):
        self.assertEqual(self.d(both(14, 14, 14)), "undetermined")

    def test_dropped_agent_is_left_out_of_totals(self):
        done = {"macmini": (3, 14, 14), "hermes": (6, 2, 0)}  # hermes 를 세면 A 가 B 에 가깝다
        v = verdict(rows(done, rounds=3, dropped="hermes"), "final", "hermes")
        self.assertEqual((v["decision"], list(v["by_agent"])), ("build_except:hermes", ["macmini"]))
        done["macmini"] = (3, 14, 11)
        self.assertEqual(verdict(rows(done, rounds=3, dropped="hermes"), "final", "hermes")["decision"], "do_not_build")


class TenPointTest(unittest.TestCase):
    def test_boundary(self):
        """36칸 가운데 3개 적으면 -8.3%p 로 합격, 4개 적으면 -11.1%p 로 떨어진다."""
        for c, want in (((13, 12), "build"), ((12, 12), "do_not_build")):
            r = rows({"macmini": (3, 14, c[0]), "hermes": (3, 14, c[1])}, rounds=3)
            self.assertEqual(verdict(r, "final")["variants"]["as_is"], want)

    def test_exactly_ten_points(self):
        from ft.verdict import _final

        def s(b, c, n=10):
            return {"A": 0, "B": b, "C": c, "n": n, "ratio": 1.0}
        self.assertEqual(_final({"macmini": s(9, 8), "hermes": s(9, 8)}, None)[0], "build")  # 정확히 -10%p
        self.assertEqual(_final({"macmini": s(900, 799, 1000), "hermes": s(900, 799, 1000)}, None)[0], "do_not_build")  # -10.1%p


class UnmeteredJudgeTest(unittest.TestCase):
    def test_conclusion_that_depends_on_the_estimate_is_undetermined(self):
        r = rows(both(5, 14, 14), {"hermes": 1.6}, rounds=3, judges=1)  # 그대로면 1.6배, 추정을 넣으면 1.23배
        v = verdict(r, "final")
        self.assertEqual(v["variants"]["as_is"], "build_except:hermes")
        self.assertEqual(v["variants"]["judge_estimate"], "build")
        self.assertEqual(v["decision"], "undetermined")

    def test_crash_only_advantage_is_undetermined(self):
        r = rows(both(3, 14, 14), rounds=3)
        for x in r:
            if x["method"] == "C":
                x["passed"] = x["task"] == "crash" or (x["round"], x["task"]) in {(i, t) for i in (1, 2, 3) for t in NAMES[:3]} | {(1, NAMES[3]), (2, NAMES[3])}
            if x["method"] == "B":
                x["passed"] = x["task"] != "crash"
        v = verdict(r, "final")
        self.assertNotEqual(v["variants"]["as_is"], v["variants"]["without_crash"])
        self.assertEqual(v["decision"], "undetermined")

    def test_round1_follows_as_is_but_says_so(self):
        v = verdict(rows(both(1, 4, 4), {"hermes": 2.1}, judges=1), "round1")
        self.assertEqual(v["decision"], "expand_except:hermes")
        self.assertEqual(len(v["reasons"]), 2)


if __name__ == "__main__":
    unittest.main()
