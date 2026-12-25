import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ft.usage import Tokens, claude_result, claude_session, claude_transcript, hermes_db, hermes_unmetered_judges


def result(i, o, r, w, extra=None):
    m = {"work": {"inputTokens": i, "outputTokens": o, "cacheReadInputTokens": r, "cacheCreationInputTokens": w}}
    if extra:
        m["judge"] = {"inputTokens": extra}
    return {"modelUsage": m, "total_cost_usd": 0.5}


def transcript(*rows):
    p = Path(tempfile.mkdtemp()) / "s.jsonl"
    p.write_text("\n".join(json.dumps({"message": {"role": "assistant", "id": i, "usage": {"input_tokens": n, "output_tokens": 1}}}) for i, n in rows) + '\n{"half')
    return p


def hermes():
    p = Path(tempfile.mkdtemp()) / "state.db"
    con = sqlite3.connect(p)
    con.executescript("""
        create table sessions(id text, cwd text, started_at real);
        create table session_model_usage(session_id text, input_tokens int, output_tokens int, cache_read_tokens int, cache_write_tokens int, estimated_cost_usd real);
        create table messages(session_id text, role text, content text, tool_calls text);
        insert into sessions values ('a','/w/1',1),('b','/w/1',2),('c','/w/2',3);
        insert into session_model_usage values ('a',1,2,3,4,0.1),('b',10,20,30,40,0.2),('c',999,999,999,999,9);""")
    done = json.dumps([{"function": {"name": "kanban_complete"}}])
    con.executemany("insert into messages values (?,?,?,?)", [("a", "user", "x", None), ("a", "assistant", "", done), ("a", "user", "계속", None), ("a", "assistant", "", done), ("c", "user", "y", None)])
    con.commit()
    con.close()
    return p


class UsageTest(unittest.TestCase):
    def test_goal_judge_is_included(self):
        self.assertEqual(claude_result(result(1, 2, 3, 4, extra=100))[0].total, 110)

    def test_same_message_id_counts_once(self):
        self.assertEqual(claude_transcript(transcript(("m1", 5), ("m1", 5), ("m2", 7))), Tokens(12, 2))

    def test_resumed_session_is_cumulative_not_summed(self):
        self.assertEqual(claude_session([result(10, 0, 0, 0), result(25, 0, 0, 0)], None)[0].total, 25)

    def test_killed_session_falls_back_to_transcript(self):
        self.assertEqual(claude_session([], transcript(("m1", 50)))[0].total, 51)
        self.assertEqual(claude_session([result(10, 0, 0, 0)], transcript(("m1", 50)))[0].total, 51)

    def test_hermes_sums_only_this_folder(self):
        t, cost = hermes_db(hermes(), "/w/1")
        self.assertEqual(t, Tokens(11, 22, 33, 44))
        self.assertAlmostEqual(cost, 0.3)

    def test_hermes_judge_calls(self):
        self.assertEqual(hermes_unmetered_judges(hermes(), "/w/1"), 3)  # 이어진 턴 1 + 신고 2


if __name__ == "__main__":
    unittest.main()
