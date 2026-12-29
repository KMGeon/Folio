"""흐름 평가(scripts/flow_eval.py): 지어낸 대화를 추출 → 드림 → 훅과 같은 검색 → 주입 글까지 돌려, 답에 필요한 값이 남는 만큼을 센다."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flow_eval  # noqa: E402
import pytest

# 지금 코드가 대역 모델로 내는 값이다 (2026-12-27에 돌려서 얻었다. 센 것 / 전체).
# 약점을 고치는 작업은 좋아진 값을 여기에 올려 적는다. 값을 내려야 통과한다면 무엇이 나빠졌는지부터 본다.
# 도구를 처음 만들었을 때의 값(고치기 전)은 docs/PERFORMANCE.md "흐름 평가" 절에 남아 있다.
BASELINE = {
    "facts_kept": 44 / 44,
    "facts_on_pages": 44 / 44,
    # 재정렬이 없는 서버는 질문의 낱말이 맞은 기억만 주입한다 (search/gate.py). 그 전에는 33/33이었지만 무관한 질문 6개에도 5개씩 주입됐다.
    # 뜻 있는 낱말이 하나뿐인 질문 하나("프린터는 집 어디에 두었지?")가 그 기준을 넘지 못한다. "근거까지"도 같은 기준을 거친다.
    "answers_injected": 32 / 33,
    "answers_with_evidence": 32 / 33,
    "answers_by_keyword": 32 / 33,  # 못 찾는 하나는 이름 뒤에 조사를 붙여 물은 질문이다 (조사까지 한 낱말이 된다)
    "unrelated_injected": 0 / 6,  # 낮을수록 좋다
    # 갈래별로 기본 검색의 주입 글에 답이 든 질문
    "answers_injected_by_kind": {
        "plain": 3 / 4,
        "detail": 7 / 7,
        "multi": 3 / 3,
        "long": 2 / 2,
        "upper": 3 / 3,
        "earlier": 5 / 5,
        "unseen": 4 / 4,
        "later": 5 / 5,
    },
}


@pytest.mark.parametrize("every_turns", [0, 1])  # 통째로, 그리고 한 번 주고받을 때마다 뽑아도 잃는 것이 없다
def test_flow_keeps_at_least_what_it_keeps_today(app, every_turns):
    report = flow_eval.run(app, flow_eval.load_cases(), every_turns=every_turns)
    got = report["metrics"]
    for name in ("facts_kept", "facts_on_pages", "answers_injected", "answers_with_evidence", "answers_by_keyword"):
        assert got[name] >= BASELINE[name], (name, report["counts"])
    assert got["unrelated_injected"] <= BASELINE["unrelated_injected"]
    by_kind = {kind: k["answers_injected"] / k["questions"] for kind, k in report["by_kind"].items()}
    assert set(by_kind) == set(BASELINE["answers_injected_by_kind"])
    for kind, base in BASELINE["answers_injected_by_kind"].items():
        assert by_kind[kind] >= base, (kind, report["by_kind"][kind])
    assert report["stored"]["pages"] > 16  # 드림이 모든 페이지의 본문을 보지는 못하는 크기여야 "unseen" 상황이 생긴다


def test_real_mode_uses_the_given_model_and_counts_by_needle(app):
    """--real 길: 묶음의 모델을 그대로 쓰고(이 시험에서는 저장소의 가짜 모델), 모델이 쓴 글이 사례와 달라도 근거 문구로 센다."""
    cases = flow_eval.parse_cases(
        {
            "kinds": {"plain": "대조군"},
            "sessions": [
                {
                    "id": "s1",
                    "repo": "shop",
                    "lines": [
                        {"uuid": "u1", "role": "user", "text": "결제 타임아웃은 얼마로 할까?"},
                        {
                            "uuid": "a1",
                            "role": "assistant",
                            "text": "결제 타임아웃은 47초로 확정했습니다",
                            "facts": [{"body": "쇼핑몰 서비스의 결제 타임아웃은 47초다", "needle": "47초", "page": "work/shop-payment"}],
                        },
                    ],
                }
            ],
            "questions": [{"q": "결제 타임아웃은 몇 초로 확정했지?", "must": ["47초"], "kind": "plain", "repo": "shop"}],
            "unrelated": ["피아노 조율은 얼마나 자주 해야 하나요?"],
        }
    )
    report = flow_eval.run(app, cases, real=True)
    assert (report["mode"], report["condition"]["extract_model"]) == ("real", "fake-extract")
    with app.db.raw_tx() as conn:
        notes = [r["body"] for r in conn.execute("select body from memory_episodes where kind = 'note'").fetchall()]
    assert notes == ["결제 타임아웃은 47초로 확정했습니다"]  # 가짜 모델은 줄을 그대로 노트로 만든다: 사례의 본문과 다른 글
    assert (report["counts"]["facts_kept"], report["counts"]["facts_on_pages"]) == (1, 1)
