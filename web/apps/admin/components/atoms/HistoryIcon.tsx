// 시계를 되감는 화살표(그려 둔 보드 cmp-notice 의 "옛 설정으로 검색 중" 표지, lucide `history`). 부품 패키지의 아이콘에 없어 같은
// 선(화면의 1.5px)으로 앱에 직접 그린다(`CircleDashed` 와 같은 방식이다). 글자와 함께 놓인 꾸밈이라 화면 읽기 프로그램에서
// 숨긴다.
export function HistoryIcon() {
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
      <path
        d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"
        vectorEffect="non-scaling-stroke"
      />
      <path d="M3 3v5h5" vectorEffect="non-scaling-stroke" />
      <path d="M12 7v5l4 2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
