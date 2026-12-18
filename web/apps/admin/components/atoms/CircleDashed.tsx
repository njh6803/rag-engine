// 점선 원(그려 둔 보드 group-list 의 "어느 지식베이스에도 들어 있지 않습니다" 표지, lucide `circle-dashed`). 부품 패키지의
// 아이콘에 없어 같은 선(화면의 1.5px)으로 직접 그린다. 부품 패키지는 복사본이라 아이콘을 더하려고 고치지 않는다. 글자와 함께 놓인
// 꾸밈이라 화면 읽기 프로그램에서 숨긴다.
export function CircleDashed() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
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
