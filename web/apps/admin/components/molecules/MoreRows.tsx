// 목록 아래의 "50건 더 보기"(eval-screen 명세 "화면". 지난 평가 실행은 20건). 다음 쪽을 읽지 못했으면 단추 바로 위에 까닭을 알린다. 긴 목록에서는 화면
// 맨 위의 알림이 단추를 누른 사람에게 보이지 않는다. 다시 누르면 다시 읽는다.
import { Button } from "@rag-engine/ui";
import { describeFailure } from "../../api/failure";
import { FailureAlert } from "./FailureAlert";

interface MoreRowsProps {
  /** 다음 쪽을 읽지 못한 까닭. 실패가 없으면 null 이다. */
  readonly failure: unknown;
  /** 실패를 알리는 제목. */
  readonly failureTitle: string;
  /** 다음 쪽을 읽는 중이다. */
  readonly loading: boolean;
  readonly onMore: () => void;
  /** 한 번에 더 읽는 줄 수. 기본은 50 이다. */
  readonly size?: number;
}

export function MoreRows({ failure, failureTitle, loading, onMore, size = 50 }: MoreRowsProps) {
  return (
    <>
      {failure === null ? null : (
        <FailureAlert title={failureTitle} {...describeFailure(failure)} />
      )}
      <div className="flex justify-center">
        <Button variant="secondary" loading={loading} onClick={onMore}>
          {`${String(size)}건 더 보기`}
        </Button>
      </div>
    </>
  );
}
