import Image from "next/image";

const SIZE = { sm: 24, lg: 88 } as const;

/**
 * The folio mark (`/folio-mark.png`). sm sits beside the name in bars, lg leads the intro and login.
 * `decorative` drops the alt text where the name "folio" is already in the same link.
 */
export function Brand({
  size = "sm",
  decorative = false,
  className,
}: {
  size?: keyof typeof SIZE;
  decorative?: boolean;
  className?: string;
}) {
  const px = SIZE[size];
  return (
    <Image
      src="/folio-mark.png"
      alt={decorative ? "" : "folio"}
      width={px}
      height={px}
      priority={size === "lg"}
      className={className}
    />
  );
}
