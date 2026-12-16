// 관리자가 주소로 시스템 화면을 열었을 때의 안내(diag-bundle 명세 "화면", 그려 둔 보드 sys-denied). 시스템 화면은 시스템 관리자만
// 다루므로 서버에 묻지 않고 머리와 이 안내만 보인다. 백업 화면의 안내(`BackupsDenied`)와 같은 짜임이다. 이 부품은 서버 요청을
// 모른다.
import { Alert } from "@rag-engine/ui";
import { ScreenHeader } from "../molecules/ScreenHeader";

export function SystemDenied() {
  return (
    <>
      <ScreenHeader title="시스템" />
      <Alert tone="info" title="이 계정으로는 볼 수 없습니다">
        시스템 화면은 시스템 관리자만 다룹니다. 진단 묶음이 필요하면 시스템 관리자에게 알리세요.
      </Alert>
    </>
  );
}
