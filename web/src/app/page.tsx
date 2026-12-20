import { MainScreen } from "@/components/landing/main-screen";

/**
 * Public main page. Signed-in visitors never see it: the proxy sends them to
 * the library home (/home). `/login` shows the same screen.
 */
export default function HomePage() {
  return <MainScreen />;
}
