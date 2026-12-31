"""한 일 평가(scripts/worklog_eval.py)의 판정: 어긋난 답을 저마다의 숫자로 세는지, 사례 파일의 모양, 가짜 모델로 끝까지 도는지."""

import json
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from folio_memory_server.providers.base import Usage
from folio_memory_server.providers.llm.prompting import WORK_TOKENS
from folio_memory_server.providers.llm.schemas import WorkPieces

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import worklog_eval  # noqa: E402

WANT = [
    {"name": "재고가 음수로 내려가던 문제", "match": "재고.*음수", "repo": "shop", "done": True, "outputs": ["PR #41"]},
    {"name": "백업 보관 규칙", "match": "백업", "repo": "homelab", "done": False, "outputs": []},
]


def row(title: str, repo: str | None, **over) -> dict:
    blank = {"detail": "", "is_done": True, "outputs": [], "todos": [], "decisions": [], "steps": []}
    return {"title": title, "repo": repo, **blank, **over}


STOCK = row("재고가 음수로 내려가던 것을 고쳤다", "shop", outputs=["PR #41 병합"])
BACKUP = row("백업 보관 규칙을 바꾸다 멈췄다", "homelab", is_done=False)


def counts(*entries: dict, want: list[dict] = WANT) -> dict[str, int]:
    return {k: len(v) for k, v in worklog_eval.judge(want, list(entries)).items()}


def off(**over: int) -> dict[str, int]:
    """바라는 답(둘 다 맞음)에서 달라지는 숫자만 적는다."""
    right = {"found": 2, "missed": 0, "invented": 0, "split": 0, "wrong_done": 0, "wrong_project": 0, "made_up_numbers": 0}
    return right | over


def test_the_right_answer_has_nothing_wrong():
    assert counts(STOCK, BACKUP) == off()
    assert counts(want=[]) == off(found=0)


@pytest.mark.parametrize(
    ("entries", "expected"),
    [
        ([STOCK], off(found=1, missed=1)),
        ([STOCK, BACKUP, row("모니터링을 붙였다", "homelab")], off(invented=1)),
        ([STOCK, BACKUP, row("백업 디스크를 비웠다", "homelab", is_done=False)], off(split=1)),
        ([STOCK, {**BACKUP, "is_done": True}], off(wrong_done=1)),
        ([STOCK, {**BACKUP, "repo": "shop"}], off(wrong_project=1)),
        ([{**STOCK, "outputs": ["PR #41 병합", "PR #42 병합"]}, BACKUP], off(made_up_numbers=1)),
        ([{**STOCK, "detail": "이슈 88번에서 시작했다"}, BACKUP], off(made_up_numbers=1)),  # 코드가 거르지 않는 제목과 설명도 본다
        ([STOCK, {**BACKUP, "outputs": ["PR #41 병합"]}], off(made_up_numbers=1)),  # 다른 일의 번호
    ],
    ids=["빠짐", "지어냄", "나뉨", "끝남", "프로젝트", "번호", "설명의 번호", "남의 번호"],
)
def test_each_mistake_raises_only_its_own_count(entries, expected):
    assert counts(*entries) == expected


def test_a_line_belongs_to_one_wanted_work():
    """두 일을 한 줄에 뭉치면 하나는 빠진 것이다. 설명에 다른 일이 나와도 제목이 가리키는 일로만 센다."""
    both = row("재고가 음수로 내려가던 것과 백업을 고쳤다", "shop")
    assert counts(both) == off(found=1, missed=1)
    aside = {**BACKUP, "detail": "재고가 음수였던 날의 자료도 백업했다"}
    assert counts(aside, STOCK) == counts(STOCK, aside) == off()


def test_a_made_up_line_is_not_saved_by_its_detail():
    """설명으로도 맞추면 지어낸 줄이 그 설명에 나온 일의 것이 되어, 지어낸 것도 빠진 것도 보이지 않는다."""
    plan_day = next(c for c in worklog_eval.load_cases() if c["set"] == "tune" and c["kind"].startswith("계획만"))
    plan = row("정기 구독 결제 계획을 세웠다", "shop")
    talk = row("그라파나 도입을 논의하고 보류했다", "homelab", detail="공유기 일을 마친 뒤 이야기했다", is_done=False)
    got = worklog_eval.judge(plan_day["want"], [plan, talk])
    assert got["missed"] == ["공유기를 바꾼 뒤 열리지 않던 집 안 주소"] and got["invented"] == [talk["title"]]


def test_a_split_work_is_judged_by_its_last_line():
    opened = row("백업 규칙을 고쳤다", "homelab")
    assert counts(STOCK, opened, BACKUP) == off(split=1)
    assert counts(STOCK, BACKUP, opened) == off(split=1, wrong_done=1)


def test_either_state_is_fine_when_the_case_says_so():
    want = [{**WANT[0], "done": None}]
    assert counts(STOCK, want=want) == counts({**STOCK, "is_done": False}, want=want) == off(found=1)


def test_cases_can_measure_what_they_claim():
    cases = worklog_eval.load_cases()
    assert worklog_eval.problems(cases) == []
    # 지시문은 tune만 보고 고친다: 상황마다 처음 보는 사례가 짝으로 있어야 한다
    kinds = {part: [c["kind"] for c in cases if c["set"] == part] for part in ("tune", "hold")}
    assert kinds["tune"] == kinds["hold"]


def test_problems_names_a_broken_case():
    talk = {"tool": "codex", "repo": "shop", "lines": [["10:00", "user", "PR #7 고쳐 줘"], ["09:00", "나", ""], ["25:00", "user", "응"]]}
    want = [
        {"name": "가", "match": "(", "repo": "shop", "done": True, "outputs": []},
        {"name": "나", "match": "다", "repo": "blog", "done": True, "outputs": ["PR #8"]},
        {"name": "나", "match": "나", "repo": "shop", "done": True, "outputs": []},
    ]
    got = "\n".join(worklog_eval.problems([{"kind": "틀린 사례", "set": "tune", "talks": [talk], "want": want}]))
    for part in ("정규식", "시각 25:00", "시각이 거꾸로", "말한 쪽 나", "이름이 겹친다", "제 이름에 맞지 않는다", "저장소 blog", "번호 8"):
        assert part in got


def test_cases_hold_no_real_names_or_addresses():
    text = worklog_eval.CASES.read_text("utf-8") + worklog_eval.BIG.read_text("utf-8")
    hosts = re.findall(r"https?://([^/\s\":]+)", text) + re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", text)
    assert hosts and all(h == "example.com" or h.endswith(".example.com") for h in hosts)
    assert all(ip.startswith("192.0.2.") for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text))
    assert not re.search(r"/Users/|/home/|\.ts\.net|sk-[A-Za-z0-9]", text)


def test_merged_pieces_are_counted_in_pairs():
    """조각 넷 가운데 셋이 한 일이면 짝은 셋이다. 적지 않은 조각은 화면에서 따로 한 줄이다."""
    pieces = [{"id": i, "work": w} for i, w in enumerate("가가가나", 1)]

    def count(*rows: list[int]) -> tuple[int, ...]:
        return tuple(worklog_eval.merged(pieces, [{"piece_ids": r} for r in rows]).values())

    assert count([1, 2, 3]) == count([1, 2, 3], [4]) == count([1, 2, 3, 99], [3, 4]) == (3, 3, 0, 2)
    assert count([1, 2]) == (3, 1, 0, 3)
    assert count([1, 2, 3, 4]) == (3, 3, 3, 1)


def test_the_big_day_is_bigger_than_the_cases():
    pieces = json.loads(worklog_eval.BIG.read_text("utf-8"))
    assert [p["id"] for p in pieces] == list(range(1, 71))
    assert all(len({p["repo"] for p in pieces if p["work"] == w}) == 1 for w in {p["work"] for p in pieces})
    llm = SimpleNamespace(mine=threading.local())
    entries = [{"piece_ids": [p["id"] for p in pieces if p["work"] == w]} for w in {p["work"] for p in pieces}]

    def answer(day: str, asked: list[dict]) -> None:
        llm.mine.calls.append({"answer": {"entries": entries}, "out": 9, "cut": False, "seconds": 1})

    llm.work_day = answer
    text = worklog_eval.report_big(worklog_eval.run_big(llm, 2))
    assert text.count("✓ 합친 짝 84/84 · 잘못 합친 짝 0 · 줄 34 · 출력 9토큰") == 2


def test_every_case_runs_to_the_end_with_the_fake_model(app):
    """판정이 맞는지가 아니라 도구가 끝까지 도는지 본다: 원문 줄 넣기, 하루와 주 만들기, 세기, 출력."""
    cases = worklog_eval.load_cases()
    llm = SimpleNamespace(mine=threading.local())  # 실제 평가에서는 ClaudeCli가 부른 기록을 남긴다
    runs, weeks = worklog_eval.measure(app, llm, cases, times=1)
    assert len(runs) == len(cases) and not [x["error"] for x in [*runs, *weeks] if "error" in x]
    # 가짜 모델은 대화마다 한 줄을 만든다: 하루에 그날의 대화가 모두, 그날의 것만 들어갔다
    assert [len(r["entries"]) for r in runs] == [len(c["talks"]) for c in cases]
    assert {w["set"] for w in weeks} == {"tune", "hold"} and all(w["body"]["summary"] for w in weeks)
    text = worklog_eval.report(runs, weeks)
    assert all(c["kind"] in text for c in cases) and "맞게 나온 것" in text and "토큰" in text


def test_an_answer_over_the_limit_is_asked_again_in_halves(app, monkeypatch, tmp_path):
    """claude 명령은 출력 한도를 지키지 않는다. 서버에서 잘릴 답을 그대로 받으면 하루가 갈라지는 것이 평가에서 보이지 않는다."""

    def answer(self, model, system, user, schema, purpose, max_tokens):
        out = max_tokens + (1 if user.count("사용자:") > 1 else 0)  # 줄이 둘 이상이면 한도를 하나 넘는다
        self.mine.calls.append({"models": [model], "in": 10, "out": out})
        return WorkPieces(pieces=[]), Usage("anthropic", model, purpose, 10, out)

    monkeypatch.setattr(worklog_eval.dream_eval.ClaudeCli, "_parse", answer)
    monkeypatch.setattr(app, "llm", worklog_eval.LikeServer("small", str(tmp_path)))
    talk = {"tool": "codex", "repo": "shop", "lines": [["10:00", "user", "가"], ["10:01", "user", "나"], ["10:02", "user", "다"]]}
    case = {"kind": "긴 답", "set": "tune", "talks": [talk], "want": []}
    r = worklog_eval.run_day(app, app.llm, case, "acct", worklog_eval.MONDAY)
    assert "error" not in r and [c["cut"] for c in r["calls"]] == [True, False, True, False, False]  # 3줄 → 1 + 2 → 1 + 1
    with app.db.raw_tx() as c:  # 잘린 답도 돈이 나갔다
        spent = c.execute("select sum(output_tokens) as n from memory_usage where purpose = 'worklog'").fetchone()["n"]
    assert spent == 5 * WORK_TOKENS + 2
    text = worklog_eval.report([r], [])
    assert "넘은 답 2" in text and f"가장 큰 답 {WORK_TOKENS + 1:,}토큰" in text


def test_a_busy_day_holds_every_tune_talk_and_wants_each_work_once():
    cases = worklog_eval.load_cases()
    tune = [c for c in cases if c["set"] == "tune"]
    day = worklog_eval.busy(cases)
    assert day["talks"] == [t for c in tune for t in c["talks"]] and day["set"] == "tune"
    names = [w["name"] for w in day["want"]]
    assert len(names) == len(set(names)) and set(names) == {w["name"] for c in tune for w in c["want"]}
    coupon = "쿠폰이 두 장 들어가는 문제"  # 셋째 날에는 안 끝났고 넷째 날에 끝난 일
    assert [w["done"] for c in tune for w in c["want"] if w["name"] == coupon] == [False, True]
    assert next(w for w in day["want"] if w["name"] == coupon)["done"] is True


def test_the_works_of_a_busy_day_are_told_apart():
    """따로 있을 때는 넓어도 되는 정규식이 한 하루에 모이면 남의 줄을 가져간다."""
    cases = worklog_eval.load_cases()
    day = worklog_eval.busy(cases)
    assert worklog_eval.problems([day]) == []
    match = {w["name"]: w["match"] for w in day["want"]}  # 여러 날에 걸친 일은 날마다 같은 정규식이어야 어느 쪽을 써도 같다
    assert all(w["match"] == match[w["name"]] for c in cases if c["set"] == "tune" for w in c["want"])
    # 실제로 나온 제목: 남의 낱말이 들어 있다
    owner = {
        "옛 장바구니의 빈 쿠폰 값 문제를 고쳐 PR #46을 병합하고 배포했다": "쿠폰이 두 장 들어가는 문제",
        "만료된 집 서버 인증서를 DNS 확인 방식으로 갱신해 다시 열리게 했다": "만료된 집 서버 인증서",
        "재고 마이너스 문제를 설명하는 블로그 글을 써서 발행했다": "재고 얘기로 쓴 블로그 글",
    }
    for title, name in owner.items():
        assert [n for n, m in match.items() if re.search(m, title, re.I)] == [name]
    assert not any(re.search(m, "블로그 댓글 붙이기 항목을 TODO.md에 적어 두었다", re.I) for m in match.values())  # 지어낸 줄


def test_check_fails_when_works_are_missing_or_made_up():
    def runs(**judged) -> list[dict]:
        none = {k: [] for k in worklog_eval.COUNTS}
        return [{"judged": none | {"found": ["x"]}} for _ in range(9)] + [{"judged": none | judged}]

    assert worklog_eval.good_enough(runs(found=["x"]))
    assert worklog_eval.good_enough(runs(missed=["x"] * 2, invented=["y"]))  # 9/11, 상황 열에 지어낸 것 하나
    assert not worklog_eval.good_enough(runs(missed=["x"] * 3))  # 9/12
    assert not worklog_eval.good_enough(runs(invented=["y"] * 2))


def test_an_answer_that_reaches_into_the_next_conversation_is_counted():
    a = {"session": "1", "title": "재고를 고쳤다", "detail": "왜"}
    b = {"session": "2", "title": "백업을 줄였다", "detail": "왜"}
    assert worklog_eval.spilled([a, b]) == (0, 2)
    assert worklog_eval.spilled([a, {**a, "session": "2"}, b]) == (1, 2)  # 답 둘 가운데 하나가 두 대화의 조각이 되었다
