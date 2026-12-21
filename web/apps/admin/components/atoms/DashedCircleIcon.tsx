// 점선 원 아이콘(Lucide `circle-dashed`, 그려 둔 보드 cmp-badge의 `dashed`). "지식베이스 없음"의 표시다. 부품 패키지의 `Icon`에
// 없는 모양이라 보드의 그림을 같은 선(1.5px, 둥근 끝)으로 직접 그린다. 글자 옆의 꾸밈이라 화면 읽기 프로그램에서 숨는다.
interface DashedCircleIconProps {
  /** 한 변의 픽셀. 상태 표지는 14, 숫자 카드와 빈 칸 알림은 20이다. */
  readonly size: 14 | 20;
}

export function DashedCircleIcon({ size }: DashedCircleIconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="shrink-0"
    >
      <path d="M10.1 2.182a10 10 0 0 1 3.8 0" vectorEffect="non-scaling-stroke" />
      <path d="M13.9 21.818a10 10 0 0 1-3.8 0" vectorEffect="non-scaling-stroke" />
      <path d="M17.609 3.721a10 10 0 0 1 2.69 2.7" vectorEffect="non-scaling-stroke" />
      <path d="M2.182 13.9a10 10 0 0 1 0-3.8" vectorEffect="non-scaling-stroke" />
      <path d="M20.279 17.609a10 10 0 0 1-2.7 2.69" vectorEffect="non-scaling-stroke" />
      <path d="M21.818 10.1a10 10 0 0 1 0 3.8" vectorEffect="non-scaling-stroke" />
      <path d="M3.721 6.391a10 10 0 0 1 2.7-2.69" vectorEffect="non-scaling-stroke" />
      <path d="M6.391 20.279a10 10 0 0 1-2.69-2.7" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
