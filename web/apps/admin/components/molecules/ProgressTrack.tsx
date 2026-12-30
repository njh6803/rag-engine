// 평가의 진행 막대(eval-screen 명세 "화면", 그려 둔 보드 eval, going). 부품 패키지의 `Progress` 는 이름을 막대 위에 늘 적고
// 막대가 흐린 글자색이라, 보드처럼 "평가 진행" 이라는 접근 이름만 두고 강조색으로 채우는 막대를 이 앱이 따로 그린다. 수의 글은
// 쓰는 쪽이 적는다.

interface ProgressTrackProps {
  /** 접근 이름. 화면에는 적지 않는다. */
  readonly label: string;
  readonly measured: number;
  readonly total: number;
}

export function ProgressTrack({ label, measured, total }: ProgressTrackProps) {
  const ratio = total > 0 ? Math.min(Math.max(measured / total, 0), 1) : 0;
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={measured}
      className="h-progress overflow-hidden rounded-full bg-bg-active"
    >
      <div className="h-full rounded-full bg-accent" style={{ width: `${String(ratio * 100)}%` }} />
    </div>
  );
}
