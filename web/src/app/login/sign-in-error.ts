import { errorMessage } from "@/components/app/states";
import { ApiError } from "@/lib/api/client";
import type { SignInText } from "@/lib/i18n/sign-in";

/** Why a sign-in request failed, in the language of the page. The server itself only speaks Korean. */
export function signInError(error: unknown, text: SignInText): string {
  if (!text.errors) return errorMessage(error);
  return (error instanceof ApiError && text.errors.byStatus[error.status]) || text.errors.other;
}
