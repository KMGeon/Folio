import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { SignInScreen } from "@/components/landing/sign-in-screen";
import { landingText } from "@/lib/i18n/landing";
import { isLocale } from "@/lib/i18n/locale";

type Props = PageProps<"/intro/[locale]/login">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) return {};
  const { signIn, meta } = landingText(locale);
  return { title: signIn.title, description: meta.description };
}

/** `/login`. The form reads `?next=` itself. */
export default async function SignInPage({ params }: Props) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return <SignInScreen locale={locale} />;
}
