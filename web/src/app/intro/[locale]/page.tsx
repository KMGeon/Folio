import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { LandingPage } from "@/components/landing/landing-page";
import { landingText } from "@/lib/i18n/landing";
import { isLocale } from "@/lib/i18n/locale";

type Props = PageProps<"/intro/[locale]">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) return {};
  const { title, description } = landingText(locale).meta;
  return { title: { absolute: title }, description };
}

/** `/`. Signed-in visitors never see it: the proxy sends them to the home screen (/home). */
export default async function IntroPage({ params }: Props) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return <LandingPage locale={locale} />;
}
