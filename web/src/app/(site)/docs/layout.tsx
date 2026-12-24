import { DocsNav } from "@/components/site/docs-nav";
import { DocsTabs } from "@/components/site/docs-tabs";

export default function DocsLayout({ children }: LayoutProps<"/docs">) {
  return (
    <>
      <DocsTabs />
      <div className="lg:grid lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-12">
        <DocsNav />
        <div className="min-w-0 pt-8 lg:pt-10">{children}</div>
      </div>
    </>
  );
}
