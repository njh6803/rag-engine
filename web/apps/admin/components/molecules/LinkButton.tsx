// 단추 모양의 링크(admin 명세 "화면"). 다른 화면으로 옮겨 가는 동작("원천 만들기", "취소")은 링크라 `<a>` 로 그리되, 모양은 부품
// 패키지의 단추(`Button`)와 같다. 부품 패키지의 단추는 `<button>` 만 그려서 이 앱이 링크용을 따로 둔다.
import Link from "next/link";

interface LinkButtonProps {
  readonly href: string;
  readonly variant?: "primary" | "secondary";
  readonly children: string;
}

const BASE =
  "inline-flex h-control shrink-0 items-center justify-center whitespace-nowrap rounded-m border px-3 text-body font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

const VARIANT = {
  primary:
    "border-transparent bg-primary text-on-primary hover:bg-primary-hover active:bg-primary-active",
  secondary: "border-border bg-transparent text-text hover:bg-bg-hover active:bg-bg-active",
} as const satisfies Record<"primary" | "secondary", string>;

/** 단추 모양의 링크 클래스. 내려받기 링크(`DownloadLink`)가 같은 모양을 쓴다. */
export function linkButtonClass(variant: "primary" | "secondary"): string {
  return `${BASE} ${VARIANT[variant]}`;
}

export function LinkButton({ href, variant = "secondary", children }: LinkButtonProps) {
  return (
    <Link href={href} className={linkButtonClass(variant)}>
      {children}
    </Link>
  );
}
