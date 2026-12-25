import { DocsTabs } from "@/components/site/docs-tabs";

export default function DocsLayout({ children }: LayoutProps<"/docs">) {
  return (
    <>
      <DocsTabs />
      {children}
    </>
  );
}
