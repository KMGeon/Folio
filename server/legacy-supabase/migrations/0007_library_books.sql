-- folio 서재에 "책과 원칙" 책장을 더한다.
-- 종류에 책(book)을 넣고, 책에는 지은이·읽기 상태·다 읽은 날을, 원칙에는 출처(내 책)와 출처 메모를 적는다.
-- 추가만 하는 변경이다 (expand). 지금 돌고 있는 코드는 열 이름을 정해 읽고, 새 열에는 기본값이 있어 영향이 없다.
-- 0006 다음, 새 코드를 배포하기 전에 먼저 실행한다.
begin;

-- 종류에 책을 더한다. 0005 에서 열에 붙여 쓴 검사의 이름이 library_docs_kind_check 다.
alter table public.library_docs drop constraint library_docs_kind_check;
alter table public.library_docs add constraint library_docs_kind_check
  check (kind in ('skill', 'principle', 'guide', 'note', 'book'));

alter table public.library_docs
  -- 책: 지은이, 읽기 상태(읽을 책·읽는 중·다 읽음), 다 읽은 날.
  add column author text not null default '' check (char_length(author) <= 120),
  add column reading_status text check (reading_status in ('todo', 'reading', 'done')),
  add column finished_on date,
  -- 원칙: 어느 책에서 얻었는지. 그 책을 지우면 원칙은 남고 출처만 빈다.
  -- 같은 계정의 책인지는 folio-api 가 저장 전에 확인한다.
  add column source_id uuid references public.library_docs(id) on delete set null,
  add column source_note text not null default '' check (char_length(source_note) <= 200);

-- 종류와 맞지 않는 값이 남지 않게 한다. folio-api 가 저장 전에 같은 규칙으로 정리한다.
alter table public.library_docs
  -- 읽기 상태는 책에만 있고, 책에는 반드시 있다.
  add constraint library_docs_reading_status_is_for_books
    check ((kind = 'book') = (reading_status is not null)),
  -- 다 읽은 날은 다 읽은 책에만 적는다.
  add constraint library_docs_finished_on_needs_done
    check (finished_on is null or reading_status = 'done'),
  -- 출처는 원칙에만 단다.
  add constraint library_docs_source_is_for_principles
    check (source_id is null or kind = 'principle');

-- "이 책에서 얻은 원칙"을 찾고, 책을 지울 때 출처를 비우는 데 쓴다.
create index library_docs_source_idx on public.library_docs(source_id) where source_id is not null;

commit;
