-- 드림 "오래된 기억 훑기": 매 분석이 오래된 기억부터 몇십 개씩 같이 살펴본다.
-- 다음 분석이 어디서부터 이어 볼지(목록에서 몇 번째인지)를 끝난 분석에 남긴다.
-- 추가만 하는 변경이라 옛 코드에는 영향이 없다. 0003 다음, 배포보다 먼저 실행한다.
alter table public.dream_runs
  add column if not exists sweep_offset integer not null default 0
  check (sweep_offset >= 0);
