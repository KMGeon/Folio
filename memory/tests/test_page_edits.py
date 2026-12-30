"""페이지 본문 고치기의 규칙 (pages/page_edits.py): 고칠 곳만 반영하고, 반영할 수 없으면 아무것도 고치지 않는다."""

import pytest

from folio_memory_server.pages.page_edits import EditError, apply
from folio_memory_server.providers.llm.schemas import LineEdit

BODY = "## 주문\n- 주문 번호는 날짜 8자리다.\n- 메모는 500자까지다.\n\n## 결제\n### 카드\n- 할부는 12개월까지다.\n### 계좌\n- 입금은 48시간 안에 한다.\n\n## 배송\n- 택배사는 세 곳이다."


def add(new, under=None):
    return LineEdit(op="add", new=new, under=under)


def test_lines_the_model_did_not_name_stay_exactly_as_they_were():
    got = apply(BODY, [LineEdit(op="replace", old="- 메모는 500자까지다.", new="- 메모는 800자까지다.")])
    assert got == BODY.replace("500자", "800자")
    assert apply(BODY, [LineEdit(op="remove", old="- 택배사는 세 곳이다.")]) == BODY.replace("\n- 택배사는 세 곳이다.", "")


def test_add_goes_to_the_end_of_its_section():
    assert apply(BODY, [add("- 취소는 1시간 안에 한다.", "## 주문")]) == BODY.replace(
        "500자까지다.", "500자까지다.\n- 취소는 1시간 안에 한다."
    )
    # 소제목은 #을 빼고 적어도 찾는다. 아래 깊이의 소제목까지가 그 구역이다
    assert apply(BODY, [add("- 결제 제한 시간은 30초다.", "결제")]) == BODY.replace(
        "48시간 안에 한다.", "48시간 안에 한다.\n- 결제 제한 시간은 30초다."
    )
    assert apply(BODY, [add("- 일시불만 된다.", "### 카드")]) == BODY.replace("12개월까지다.", "12개월까지다.\n- 일시불만 된다.")


def test_add_without_a_section_or_with_a_new_one_goes_to_the_end():
    assert apply(BODY, [add("- 맨 끝 줄")]) == BODY + "\n- 맨 끝 줄"
    assert apply(BODY + "\n\n", [add("- 맨 끝 줄")]) == BODY + "\n- 맨 끝 줄"
    assert apply(BODY, [add("- 후기는 30일 안에 쓴다.", "## 후기")]) == BODY + "\n\n## 후기\n- 후기는 30일 안에 쓴다."
    assert apply(BODY, [add("- 후기는 30일 안에 쓴다.", "후기")]) == BODY + "\n\n## 후기\n- 후기는 30일 안에 쓴다."
    assert apply("", [add("- 첫 줄", "## 처음")]) == "## 처음\n- 첫 줄"


def test_a_line_that_is_already_there_is_not_added_twice():
    assert apply(BODY, [add("-  메모는   500자까지다.")]) is BODY  # 빈칸만 다르다 → 바뀐 것이 없다
    assert apply(BODY, [add("메모는 500자까지다.\n- 새 줄")]) == BODY + "\n- 새 줄"  # 여러 줄이면 없는 줄만


def test_old_matches_whole_lines_whatever_the_spacing_or_bullet():
    want = BODY.replace("- 할부는 12개월까지다.", "- 할부는 6개월까지다.")
    assert apply(BODY, [LineEdit(op="replace", old="할부는  12개월까지다.", new="- 할부는 6개월까지다.")]) == want
    with pytest.raises(EditError):  # 줄의 일부로는 찾지 않는다. 다른 줄의 같은 낱말을 잘못 고치지 않게
        apply(BODY, [LineEdit(op="replace", old="12개월까지다", new="- x")])


@pytest.mark.parametrize(
    "edit",
    [
        LineEdit(op="replace", old="- 본문에 없는 줄", new="- x"),
        LineEdit(op="remove", old="- 본문에 없는 줄"),
        LineEdit(op="replace", old="- 메모는 500자까지다.", new=" "),
        LineEdit(op="replace", old=None, new="- x"),
        LineEdit(op="add", new=None),
    ],
)
def test_an_edit_that_cannot_be_applied_raises_and_nothing_is_half_done(edit):
    ok = add("- 먼저 받은 줄")
    with pytest.raises(EditError):
        apply(BODY, [ok, edit])


def test_edits_apply_in_order():
    edits = [
        add("- 새 줄", "## 배송"),
        LineEdit(op="replace", old="- 새 줄", new="- 고친 새 줄"),
        LineEdit(op="remove", old="- 택배사는 세 곳이다."),
    ]
    assert apply(BODY, edits) == BODY.replace("- 택배사는 세 곳이다.", "- 고친 새 줄")
