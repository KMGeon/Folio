import Link from "next/link";

export default function SiteNotFound() {
  return (
    <div className="py-16">
      <h1 className="text-[26px] leading-[1.3] font-bold">없는 페이지입니다</h1>
      <p className="mt-2 text-base text-fg-muted">
        주소가 바뀌었거나 잘못 적혔습니다.{" "}
        <Link href="/docs" className="font-medium text-brand underline underline-offset-2">
          문서 목록
        </Link>
        에서 찾아보세요.
      </p>
    </div>
  );
}
