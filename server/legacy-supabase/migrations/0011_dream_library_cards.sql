-- 드림 하네스 카드(규칙·스킬·에이전트·훅)는 이제 승인하면 folio 서재(규칙은 지침, 나머지는 스킬 페이지)에
-- 바로 저장하고 "반영됨"이 된다. Mac의 플러그인이 가져가던 "승인됨" 단계는 없어졌다.
-- 그래서 옛 방식으로 "승인됨"에 머문 하네스 카드는 처리할 길이 없으니 "거절됨"으로 닫는다.
-- decided_at은 지금으로, decided_by(owner/auto)는 그대로 둔다. 기억 카드는 건드리지 않는다.
-- 데이터만 바꾸고, 다시 실행해도 같은 결과라 안전하다(이미 거절된 카드는 조건에 걸리지 않는다).
-- 배포 전에 한 번 실행하고, 배포 뒤에 한 번 더 실행해 그 사이 옛 코드가 "승인됨"으로 옮긴 카드도 닫는다.
-- dream_cards.status의 check 조건에는 'approved'를 남겨 둔다(옛 기록 호환).
update public.dream_cards
set status = 'rejected',
    decided_at = now()
where status = 'approved'
  and kind like 'harness\_%';
