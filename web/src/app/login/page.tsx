import type { Metadata } from "next";

import { MainScreen } from "@/components/landing/main-screen";

export const metadata: Metadata = { title: "로그인" };

/** The same screen as `/`; the form reads `?next=` itself. */
export default function LoginPage() {
  return <MainScreen />;
}
