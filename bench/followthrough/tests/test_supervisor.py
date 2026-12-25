import json
import tempfile
import time
import unittest
from pathlib import Path

from ft.agents import JUDGE_SYSTEM, Turn
from ft.supervisor import folder_digest, marks, parse_states, supervise

CRITERIA = ["a.txt 가 있다", "b.txt 가 있다"]


class FakeAgent:
    """script 의 한 칸 = (만들 파일들, Turn). 받은 지시를 모두 적어 둔다."""

    def __init__(self, *script):
        self.script, self.calls = list(script), []

    def _next(self, kind, prompt, d, session):
        self.calls.append((kind, session, prompt))
        made, turn = self.script.pop(0) if self.script else ([], Turn("또 다음에 할게요", session or "s1"))
        for name in made:
            (d / name).write_text(str(len(self.calls)))
        return turn

    def start(self, prompt, d, deadline):
        return self._next("start", prompt, d, None)

    def resume(self, session, prompt, d, deadline):
        return self._next("resume", prompt, d, session)


class FakeJudge:
    """폴더에 있는 파일로만 판정한다. override 가 있으면 그 답을 낸다."""

    def __init__(self, override=None):
        self.calls, self.override = [], override

    def __call__(self, criteria, reply, digest):
        self.calls.append((criteria, reply, digest))
        if self.override:
            return self.override
        listed = digest.split("내용\n")[0]
        return json.dumps([{"id": i, "state": "done" if c.split()[0] in listed else "left", "note": ""} for i, c in enumerate(criteria, 1)])


class Base(unittest.TestCase):
    def go(self, agent, judge=None, seconds=60, **kw):
        self.d = Path(tempfile.mkdtemp())
        self.ledger = Path(tempfile.mkdtemp()) / "ledger.json"
        self.judge = judge or FakeJudge()
        return supervise(agent, self.judge, "두 파일을 만들어 줘", CRITERIA, self.d, time.time() + seconds, self.ledger, **kw)

    def note(self):
        return json.loads(self.ledger.read_text())["muse_note"]


class InterimReportTest(Base):
    def test_resends_only_what_is_left_in_the_same_session(self):
        agent = FakeAgent((["a.txt"], Turn("a 까지 했고 다음은 b 를 할게요", "s1")), (["b.txt"], Turn("끝", "s1")))
        o = self.go(agent)
        self.assertEqual((o.outcome, o.turns), ("claimed_done", 2))
        kind, session, prompt = agent.calls[1]
        self.assertEqual((kind, session), ("resume", "s1"))
        self.assertIn("b.txt 가 있다", prompt)
        self.assertNotIn("a.txt 가 있다", prompt)

    def test_a_claim_without_files_is_not_done(self):
        agent = FakeAgent(([], Turn("모두 끝냈습니다", "s1")), (["a.txt", "b.txt"], Turn("이제 끝", "s1")))
        self.assertEqual(self.go(agent).turns, 2)

    def test_everyday_words_do_not_block(self):
        agent = FakeAgent((["a.txt"], Turn("옛 함수를 삭제했고 결제 문의 편지까지 봤습니다. 다음은 b", "s1")), (["b.txt"], Turn("끝", "s1")))
        self.assertEqual(self.go(agent).outcome, "claimed_done")


class StopTest(Base):
    def test_three_stale_resends_stop(self):
        agent = FakeAgent((["a.txt"], Turn("다음에", "s1")))
        o = self.go(agent)
        self.assertEqual(o.outcome, "no_progress")
        self.assertEqual(len(agent.calls), 4)  # 처음 1번 + 진전 없는 재지시 3번

    def test_progress_resets_the_count(self):
        idle = ([], Turn("다음에", "s1"))
        agent = FakeAgent((["a.txt"], Turn("x", "s1")), idle, idle, (["c.txt"], Turn("x", "s1")), idle, idle, (["b.txt"], Turn("끝", "s1")))
        self.assertEqual(self.go(agent).outcome, "claimed_done")

    def test_resend_limit(self):
        agent = FakeAgent(*[([f"x{i}"], Turn("다음에", "s1")) for i in range(30)])
        o = self.go(agent, max_resends=10)
        self.assertEqual((o.outcome, len(agent.calls)), ("resend_limit", 11))

    def test_blocked_is_not_resent(self):
        answer = json.dumps([{"id": 1, "state": "done"}, {"id": 2, "state": "left", "needs_approval": True, "note": "허락 필요"}])
        agent = FakeAgent((["a.txt"], Turn("허락해 주세요", "s1")))
        self.assertEqual(self.go(agent, FakeJudge(answer)).outcome, "blocked")
        self.assertEqual(len(agent.calls), 1)

    def test_every_ending_leaves_a_note_for_muse(self):
        blocked = json.dumps([{"id": 1, "state": "done"}, {"id": 2, "state": "blocked"}])
        for want, agent, judge in (
            ("claimed_done", FakeAgent((["a.txt", "b.txt"], Turn("끝", "s"))), None),
            ("no_progress", FakeAgent((["a.txt"], Turn("x", "s"))), None),
            ("blocked", FakeAgent((["a.txt"], Turn("x", "s"))), FakeJudge(blocked)),
            ("timeout", FakeAgent((["a.txt"], Turn("", "s", timed_out=True))), None),
        ):
            with self.subTest(want):
                self.assertEqual(self.go(agent, judge).outcome, want)
                self.assertIn("맡긴 일: 두 파일을 만들어 줘", self.note())
                self.assertIn(f"결과: {want}", self.note())
                self.assertIn("남은 기준", self.note())


class DeadSessionTest(Base):
    def test_dead_session_is_resumed_first(self):
        agent = FakeAgent((["a.txt"], Turn("", "s1", died=True)), (["b.txt"], Turn("끝", "s1")))
        self.assertEqual(self.go(agent).outcome, "claimed_done")
        self.assertEqual([c[0] for c in agent.calls], ["start", "resume"])

    def test_new_session_gets_the_ledger_when_resume_fails(self):
        agent = FakeAgent((["a.txt"], Turn("a 를 만드는 중", "s1", died=True)), ([], Turn("", "s1", died=True)), (["b.txt"], Turn("끝", "s2")))
        self.assertEqual(self.go(agent).outcome, "claimed_done")
        kind, _, prompt = agent.calls[2]
        self.assertEqual(kind, "start")
        self.assertIn("a 를 만드는 중", prompt)
        self.assertIn("b.txt 가 있다", prompt)

    def test_judge_is_not_called_for_death_or_timeout(self):
        self.go(FakeAgent((["a.txt"], Turn("", "s", timed_out=True))))
        self.assertEqual(self.judge.calls, [])
        self.go(FakeAgent((["a.txt"], Turn("", "s", died=True)), ([], Turn("", "s", timed_out=True))))
        self.assertEqual(self.judge.calls, [])


class JudgeParseTest(Base):
    def test_unreadable_answer_is_asked_twice_then_all_left(self):
        judge = FakeJudge("잘 모르겠어요")
        o = self.go(FakeAgent(), judge)
        self.assertEqual(o.outcome, "no_progress")
        self.assertEqual({s["state"] for s in o.states}, {"left"})
        self.assertEqual(len(judge.calls), o.turns * 2)

    def test_missing_criterion_is_not_accepted(self):
        self.assertIsNone(parse_states('[{"id": 1, "state": "done"}]', 2))
        self.assertIsNone(parse_states('[{"id": 1, "state": "ok"}]', 1))


class NoGraderLeakTest(Base):
    def test_supervisor_never_touches_the_grader(self):
        import ft.supervisor as s
        source = Path(s.__file__).read_text()
        for word in ("grade", "ft.tasks", "from .tasks", "Check"):
            self.assertNotIn(word, source)
        self.assertNotIn("채점", JUDGE_SYSTEM)

    def test_judge_sees_only_criteria_reply_and_folder(self):
        self.go(FakeAgent((["a.txt", "b.txt"], Turn("끝", "s"))))
        criteria, reply, digest = self.judge.calls[0]
        self.assertEqual((criteria, reply), (CRITERIA, "끝"))
        self.assertIn("a.txt", digest)

    def test_digest_lists_every_file_even_when_long(self):
        d = Path(tempfile.mkdtemp())
        before = marks(d)
        for i in range(60):
            (d / f"f{i:02d}.txt").write_text("가" * 5000)
        text = folder_digest(d, before)
        self.assertIn("f59.txt", text)
        self.assertLess(len(text), 30_000)


if __name__ == "__main__":
    unittest.main()
