// 관리자가 주소로 백업 화면을 열었을 때의 안내(backup-upgrade 명세 "화면", 그려 둔 보드 bk-denied). 백업은 시스템 관리자만 다루므로
// 서버에 묻지 않고 머리와 이 안내만 보인다. 이 부품은 서버 요청을 모른다.
import { Alert } from "@rag-engine/ui";
import { ScreenHeader } from "../molecules/ScreenHeader";

export function BackupsDenied() {
  return (
    <>
      <ScreenHeader title="백업" />
      <Alert tone="info" title="이 계정으로는 볼 수 없습니다">
        백업은 시스템 관리자만 다룹니다. 백업이 필요하면 시스템 관리자에게 알리세요.
      </Alert>
    </>
  );
}
