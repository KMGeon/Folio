-- 배움(책·원칙) 제거: 책·원칙 글을 지우고, 그 둘만 쓰던 칸과 규칙을 없앤다.
-- 서재에는 스킬·지침·메모만 남는다.
delete from app.library_docs where kind in ('book', 'principle');

alter table app.library_docs
  drop constraint library_docs_reading_status_is_for_books,
  drop constraint library_docs_finished_on_needs_done,
  drop constraint library_docs_source_is_for_principles,
  drop constraint library_docs_kind_check;

drop index if exists app.library_docs_source_idx;

alter table app.library_docs
  drop column author,
  drop column reading_status,
  drop column finished_on,
  drop column source_id,
  drop column source_note;

alter table app.library_docs
  add constraint library_docs_kind_check check (kind in ('skill', 'guide', 'note'));
