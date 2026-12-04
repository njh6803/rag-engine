// 동기화의 진행 막대(admin 명세 "동기화의 진행"). 막대는 `처리한 수 / 목록의 수` 다. 목록을 받기 전(`listed` 가 null)이면 막대 대신
// "목록을 받는 중"을 도는 표시로 보이고, 파일이 하나도 없으면(`listed` 가 0) 0 으로 나누지 않고 다 찬 막대를 그린다. 처리한 수가
// 없는 옛 기록에는 막대를 그리지 않는다.
import { Progress } from "@rag-engine/ui";
import { count } from "../../format/time";
import { progressOf } from "../../format/sources";
import type { SyncRecord } from "../../api/sources";

interface SyncProgressProps {
  readonly record: SyncRecord;
}

export function SyncProgress({ record }: SyncProgressProps) {
  const view = progressOf(record);
  switch (view.kind) {
    case "listing":
      return <Progress value={null} label="목록을 받는 중" />;
    case "empty":
      // 끝 값이 0 이하면 막대가 비므로 1 에 1 로 다 찬 막대를 그린다.
      return <Progress value={1} max={1} label="읽을 파일이 없습니다" />;
    case "bar":
      return (
        <Progress
          value={view.processed}
          max={view.listed}
          label={`파일 ${count(view.processed)} / ${count(view.listed)}개를 읽었습니다`}
        />
      );
    case "none":
      return null;
  }
}
