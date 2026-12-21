import type { DOMAIN_LABELS } from "@/lib/format";

export type SampleMemory = {
  domain: keyof typeof DOMAIN_LABELS;
  text: string;
  project: string;
  category: string;
  /** Written out, not computed: the list never changes. */
  when: string;
};

/**
 * Made-up memories for the public main page, one per 영역. Never real data:
 * the page is shown to visitors who are not signed in.
 */
export const SAMPLE_MEMORIES: readonly SampleMemory[] = [
  {
    domain: "company",
    text: "배포 전에는 테스트를 모두 돌리고, 실패가 하나라도 있으면 배포하지 않는다",
    project: "주문 서비스",
    category: "규칙",
    when: "3분 전",
  },
  {
    domain: "personal-dev",
    text: "새 기능은 작은 단위로 나눠 올리고 리뷰는 하루 안에 끝낸다",
    project: "개인 블로그",
    category: "작업 방식",
    when: "2시간 전",
  },
  {
    domain: "study",
    text: "영어 단어는 하루 20개씩 외우고 주말에 한 번 복습한다",
    project: "영어 공부",
    category: "습관",
    when: "어제",
  },
  {
    domain: "life",
    text: "토마토 모종은 사흘에 한 번 물을 준다",
    project: "베란다 텃밭",
    category: "할 일",
    when: "3일 전",
  },
];

export type FeedMemory = {
  domain: keyof typeof DOMAIN_LABELS;
  /** Which (made-up) agent wrote it down. */
  agent: string;
  text: string;
  project: string;
};

/**
 * Made-up memories the landing page's live feed types out one by one, in a
 * loop. Never real data: the page is shown to visitors who are not signed in.
 */
export const FEED_MEMORIES: readonly FeedMemory[] = [
  { domain: "company", agent: "Claude Code", text: "배포 전에는 테스트를 모두 돌린다", project: "주문 서비스" },
  { domain: "personal-dev", agent: "Codex", text: "새 기능은 작은 단위로 나눠 올린다", project: "개인 블로그" },
  { domain: "study", agent: "Antigravity", text: "영어 단어는 하루 20개, 주말에 복습", project: "영어 공부" },
  { domain: "life", agent: "Hermes", text: "토마토 모종은 사흘에 한 번 물을 준다", project: "베란다 텃밭" },
  { domain: "company", agent: "Codex", text: "결제 API 타임아웃은 30초로 맞춘다", project: "주문 서비스" },
  { domain: "personal-dev", agent: "Claude Code", text: "글 목록은 최신순, 한 쪽에 10개", project: "개인 블로그" },
  { domain: "study", agent: "Claude Code", text: "알고리즘은 하루 한 문제, 풀이는 말로 설명", project: "코딩 테스트" },
  { domain: "life", agent: "Hermes", text: "월요일 아침엔 분리수거를 내놓는다", project: "집안일" },
  { domain: "company", agent: "Antigravity", text: "회의록은 결정과 담당자만 남긴다", project: "팀 운영" },
  { domain: "personal-dev", agent: "Codex", text: "이미지는 올리기 전에 웹 형식으로 줄인다", project: "사진 앨범" },
];
