"""드림 평가(scripts/dream_eval.py)의 판정: 사례 파일의 모양, 옛 줄이 남았는지 세는 법, 가짜 모델로 끝까지 도는지."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dream_eval  # noqa: E402


def test_cases_can_measure_what_they_claim():
    cases, shelf, library = dream_eval.load_cases()
    assert dream_eval.problems(cases, shelf, library) == []
    assert {c["set"] for c in cases if c["area"] == "pages"} == {"tune", "hold", "facts"}
    # 지시문은 tune만 보고 고친다: 페이지 사례도 상황마다 hold가 짝으로 있어야 한다
    kinds = {(c["kind"], c["set"]) for c in cases if c["area"] == "pages" and c["set"] != "facts"}
    assert {k for k, part in kinds if part == "tune"} == {k for k, part in kinds if part == "hold"}


def test_problems_names_a_broken_case():
    case = {
        "kind": "틀린 사례",
        "set": "tune",
        "use": [["없는-페이지", 100]],
        "hide": ["work/없음"],
        "dreams": [{"notes": [{}], "marks": [], "where": [["(", "x"]], "ㅁ": 1}],
    }
    got = "\n".join(dream_eval.problems([case], {}, [{}] * 20))
    assert "선반에 없는 페이지" in got and "모르는 칸 ㅁ" in got and "marks는 노트마다" in got and "정규식이 틀렸다" in got
    assert "hide에 적은 work/없음" in got and "hide는 페이지가" in got


def test_cut_keeps_whole_lines_and_drops_a_trailing_heading():
    lines = ["## 가", "- 하나 1", "## 나", "- 둘 2"]
    assert dream_eval.cut(lines, 1000) == "\n".join(lines)
    assert dream_eval.cut(lines, len("## 가\n- 하나 1\n## 나")) == "## 가\n- 하나 1"


def test_survival_tells_same_reworded_and_lost():
    before = {
        "work/a": "## 결제\n- 제한 시간은 30초다.\n- 실패하면 세 번까지 다시 시도한다.\n- `PAY_SLOW`로 기록한다.\n- 환불은 관리자만 한다."
    }
    now = {
        "work/a": "## 결제\n- 제한 시간은 45초다.\n- `PAY_SLOW` 오류로 남긴다.",
        "work/b": "- 실패하면 세 번까지 다시 시도한다.",  # 다른 페이지로 옮겨도 남은 것이다
    }
    got = dream_eval.survival(before, now, changing=["30초"])
    assert got["same"] == ["- 실패하면 세 번까지 다시 시도한다."]
    assert got["reworded"] == ["- `PAY_SLOW`로 기록한다."]  # 값이 한 줄에 그대로 있다
    assert got["lost"] == ["- 환불은 관리자만 한다."]
    # 바뀐다고 적지 않은 줄의 값이 달라지면 사라진 것이다
    assert dream_eval.survival(before, now, changing=[])["lost"] == ["- 제한 시간은 30초다.", "- 환불은 관리자만 한다."]


def test_judge_pages_checks_home_count_and_lines():
    before = {"work/shop-coupon": "- 쿠폰은 14일 뒤에 만료된다."}
    want = {"where": [["20,000원", "work/shop-coupon"]], "new_pages": [0, 0], "intact": True}
    bad, seen = dream_eval.judge_pages(want, before, {"work/shop-coupon": "- 쿠폰은 14일 뒤에 만료된다.\n- 20,000원 이상에만 쓴다."})
    assert bad == [] and seen["made"] == [] and seen["made_ok"]
    bad, seen = dream_eval.judge_pages(want, before, {**before, "work/shop-coupon-rule": "- 20,000원 이상에만 쓴다."})
    assert len(bad) == 2 and "바라는 곳 work/shop-coupon" in bad[0] and "새 페이지 1장" in bad[1]
    assert not seen["made_ok"] and seen["lines"]["lost"] == []


def test_every_page_case_runs_to_the_end_with_the_fake_model(app, monkeypatch):
    """판정이 맞는지가 아니라 도구가 끝까지 도는지 본다: 미리 둔 페이지 색인, 나눠 읽기, 다시 읽기, 줄 세기."""
    cases, shelf, library = dream_eval.load_cases()
    mine = [c for c in cases if c["area"] == "pages" and c["set"] != "facts"]
    real, recorder = app.llm.dream, SimpleNamespace(mine=SimpleNamespace(calls=[]))  # 실제 평가에서는 ClaudeCli가 부른 기록을 남긴다

    def recording(profile, eps, pages, *a, **k):
        out, usage = real(profile, eps, pages, *a, **k)
        shown = [f"{p['type']}/{p['slug']}" for p in pages if p["full"]]
        call = {"models": ["fake"], "session": "", "tries": 1, "answer": out.model_dump(), "in": 0, "out": 0, "asked": 0, "shown": shown}
        recorder.mine.calls.append(call)
        return out, usage

    monkeypatch.setattr(app.llm, "dream", recording)
    monkeypatch.setattr(dream_eval.dream, "_near_pages", dream_eval.dream._near_pages)  # hide_pages가 바꿔 끼운 것을 시험 뒤에 되돌린다
    dream_eval.hide_pages()
    runs = [dream_eval.run_case(app, recorder, c, f"t{i}", shelf, library) for i, c in enumerate(mine)]
    assert runs and not [r["error"] for r in runs if "error" in r]
    many = [r for r, c in zip(runs, mine, strict=True) if c.get("library")]
    assert many and all(len(r["steps"][-1]["pages"]) > 15 for r in many)
    assert all(r["unread"] == 0 for r in runs)
    blind = [(r, c["hide"]) for r, c in zip(runs, mine, strict=True) if c.get("hide")]
    assert blind and all(not set(hide) & set(r["calls"][0]["shown"]) for r, hide in blind)  # hide에 적은 페이지는 본문 없이 보였다
    text = dream_eval.report(runs)
    assert "페이지 사례 맞음" in text and "옛 줄" in text
