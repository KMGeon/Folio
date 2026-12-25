import type { Locale } from "./locale";

/** `?error=` codes the server comes back from Google with. */
type GoogleError = "not_allowed" | "cancelled" | "state" | "expired";

export type SignInText = {
  loading: string;
  failedToLoad: string;
  retry: string;
  google: string;
  googlePending: string;
  googleErrors: Record<GoogleError, string>;
  googleFailed: string;
  handle: string;
  password: string;
  submit: string;
  submitting: string;
  setupLead: string;
  code: string;
  codeHint: string;
  handleHint: string;
  newPassword: string;
  passwordHint: (min: number) => string;
  create: string;
  creating: string;
  /**
   * What to say for a refused request, by HTTP status (0: the server did not answer).
   * null shows the server's own words, which are Korean.
   */
  errors: { byStatus: Record<number, string>; other: string } | null;
};

const ko: SignInText = {
  loading: "불러오는 중입니다",
  failedToLoad: "불러오지 못했습니다",
  retry: "다시 시도",
  google: "Google로 로그인",
  googlePending: "Google로 이동하는 중입니다",
  googleErrors: {
    not_allowed: "이 Google 계정은 등록되어 있지 않습니다. 관리자에게 문의하세요",
    cancelled: "Google 로그인을 취소했습니다",
    state: "로그인을 이어가지 못했습니다. 주소창의 주소가 서버에 설정한 주소와 같은지 확인하고 다시 시도해 주세요",
    expired: "로그인 시간이 지났습니다. 다시 시도해 주세요",
  },
  googleFailed: "Google 로그인에 실패했습니다. 다시 시도해 주세요",
  handle: "아이디",
  password: "비밀번호",
  submit: "로그인",
  submitting: "로그인하는 중입니다",
  setupLead: "처음 여는 서버입니다. 관리자 계정을 만드세요.",
  code: "설치 코드",
  codeHint: "서버 설정 파일의 FOLIO_SETUP_CODE",
  handleHint: "영문자와 숫자 2~32자",
  newPassword: "새 비밀번호",
  passwordHint: (min) => `${min}자 이상`,
  create: "관리자 만들기",
  creating: "만드는 중입니다",
  errors: null,
};

const en: SignInText = {
  loading: "Loading",
  failedToLoad: "This did not load",
  retry: "Try again",
  google: "Sign in with Google",
  googlePending: "Going to Google",
  googleErrors: {
    not_allowed: "This Google account is not registered here. Ask your admin",
    cancelled: "You cancelled the Google sign-in",
    state: "The sign-in could not continue. Check that this page's address matches the one set on the server, then try again",
    expired: "The sign-in took too long. Try again",
  },
  googleFailed: "Google sign-in failed. Try again",
  handle: "Username",
  password: "Password",
  submit: "Sign in",
  submitting: "Signing in",
  setupLead: "This server is new. Create its admin account.",
  code: "Setup code",
  codeHint: "FOLIO_SETUP_CODE in the server's settings file",
  handleHint: "2 to 32 letters and digits",
  newPassword: "New password",
  passwordHint: (min) => `At least ${min} characters`,
  create: "Create admin",
  creating: "Creating",
  errors: {
    byStatus: {
      0: "The server did not answer. Try again in a moment",
      401: "That username or password is not right",
      403: "The server refused this. Check the setup code if you entered one, and that this page's address matches FOLIO_PUBLIC_URL",
      409: "This server already has an admin. Sign in instead",
      422: "The server did not accept what you entered. Check each field",
      429: "Too many wrong attempts. Wait a little, then try again",
      503: "The server cannot sign anyone in right now. Check its settings",
    },
    other: "Something went wrong. Try again in a moment",
  },
};

const SIGN_IN: Record<Locale, SignInText> = { en, ko };

export function signInText(locale: Locale): SignInText {
  return SIGN_IN[locale];
}
