import { PixelLink } from "@/components/landing/parts";
import { PageBanner } from "@/components/site/page-banner";

export default function SiteNotFound() {
  return (
    <PageBanner title={["없는 페이지입니다"]} lead="주소가 바뀌었거나 잘못 적혔습니다. 문서 목록에서 찾아보세요." scene="docs">
      <PixelLink href="/docs">
        문서 목록
      </PixelLink>
    </PageBanner>
  );
}
