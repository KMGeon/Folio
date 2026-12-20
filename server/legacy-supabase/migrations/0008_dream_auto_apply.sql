-- 드림 자동 반영: 분석이 끝나면 사람 승인 없이 제안 카드를 반영할지 계정마다 정한다.
-- 켜져 있으면 기억 카드는 서버가 바로 mem0에 반영하고, 규칙·스킬·에이전트 카드는 "승인됨"으로 옮겨
-- Mac의 플러그인이 다음 업로드 때 가져가 파일에 넣게 한다. 훅 카드는 Mac에서 명령이 자동으로
-- 실행되는 것이라 자동으로 옮기지 않고 사람 승인을 기다린다.
-- 추가만 하는 변경이라 옛 코드에는 영향이 없다. 0007 다음, 배포보다 먼저 실행한다.
alter table public.accounts
  add column if not exists dream_auto_apply boolean not null default false;

-- 카드를 누가 처리했는지: owner(웹에서 사람이) 또는 auto(자동 반영).
-- 이 열을 더하기 전에 처리된 카드는 비어 있다(모두 사람이 처리했다).
alter table public.dream_cards
  add column if not exists decided_by text
  check (decided_by in ('owner', 'auto'));
