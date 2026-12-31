// 과녁(그려 둔 보드 miss 의 "기대 근거" 표지, lucide `target`). 부품 패키지의 아이콘에 없어 같은 선(화면의 1.5px)으로 앱에 직접
// 그린다(`HistoryIcon` 과 같은 방식이다). 글자와 함께 놓인 꾸밈이라 화면 읽기 프로그램에서 숨긴다.
export function TargetIcon() {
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
      <circle cx="12" cy="12" r="10" vectorEffect="non-scaling-stroke" />
      <circle cx="12" cy="12" r="6" vectorEffect="non-scaling-stroke" />
      <circle cx="12" cy="12" r="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
