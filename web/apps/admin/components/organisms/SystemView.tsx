"use client";

// 시스템 화면의 본문(diag-bundle 명세 "화면", 그려 둔 보드 sys-b, Main, sys-empty, sys-del, sys-m, sys-creating, sys-timeout, sys-cmd).
// 위에서부터 화면 머리(제목, 설명, "새로 고침", "진단 묶음 생성"), 알림(읽지 못한 알림, 생성이 실패한 알림), "진단 묶음" 절(가장 최근
// 묶음의 점검 결과 상자, 목록, 남길 개수의 글, "묶음을 보내기 전에" 알림), "릴리스" 절, "명령으로 생성" 절이다.
//
// 이 화면은 스스로 다시 읽지 않는다. "새로 고침"을 누르거나 묶음을 만들거나 삭제한 뒤에만 다시 읽는다(읽기는 화면(pages)과 훅의
// 일이다). 묶음 폴더가 없는 설치(`folderMissing`)는 묶음 절의 상자와 목록 자리에 경고 알림 하나가 서고, 릴리스 절은 그대로 보이며
// "진단 묶음 생성"이 꺼진다. 만들다 폴더가 없다는 답을 받았을 때도 같다.
//
// 묶음을 만드는 동안(최대 30초 남짓) 단추가 꺼지고 "점검하는 중입니다"가 선다. 실패는 머리 아래에 알림 하나로 서고(시간 초과는 경고,
// 이미 생성하는 중은 정보, 파일을 쓰지 못함은 위험, 그 밖은 실패 알림), 새 실패가 오면 바뀌고 "새로 고침"이나 "진단 묶음 생성"을
// 누를 때까지 남는다. 읽지 못한 알림(`notice`)과 생성 알림은 서로 다른 일의 실패라 함께 나면 둘 다 위아래로 선다(읽지 못한 알림이
// 위). "한 번에 하나만"은 생성 알림끼리의 규칙이다. 시간 초과 알림의 링크는 맨 아래의 "명령으로 생성" 절을 펴고 그 자리로 내려간다.
//
// 이 부품은 서버 요청을 모른다. 쓰기는 `actions` 로 받고, 읽은 값은 props 로 받는다. 아직 읽은 값이 없으면 읽는 중 표시만 그린다.
import { Alert, Button, Progress } from "@rag-engine/ui";
import { type ReactNode, useId, useState } from "react";
import {
  createFailureKind,
  type DiagnosticBundle,
  type DiagnosticBundleList,
  type ReleaseInfo,
} from "../../api/diagnostics";
import { describeFailure } from "../../api/failure";
import {
  bundleRow,
  CREATE_FAILED_TITLE,
  CREATING_NOTE,
  IN_PROGRESS_NOTICE,
  retentionNote,
  TIMEOUT_NOTICE,
  WRITE_FAILED_NOTICE,
} from "../../format/diagnostics";
import type { DiagnosticActions } from "../../hooks/queries/diagnostics";
import { FailureAlert } from "../molecules/FailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { type BundleToDelete, DeleteDiagnosticBundleDialog } from "./DeleteDiagnosticBundleDialog";
import { DiagnosticBundleTable } from "./DiagnosticBundleTable";
import { DiagnosticCommandSection } from "./DiagnosticCommandSection";
import { DiagnosticResultBox } from "./DiagnosticResultBox";
import { ReleaseSection } from "./ReleaseSection";

/** 머리의 설명. 시각의 시간대 이름은 목록을 읽은 뒤에 끝에 붙는다. */
const DESCRIPTION =
  "설치가 고장 났을 때 원인을 찾도록 지금 상태를 점검해 파일 하나로 묶은 진단 묶음을 생성하고 내려받습니다. 이 설치의 릴리스 번호와 계약 버전도 여기서 봅니다.";

interface SystemViewProps {
  /** 읽은 목록 응답(묶음들, 남길 개수, 시간대, 가장 최근 묶음의 점검 결과). 아직 읽지 못했으면 null 이다. */
  readonly list: DiagnosticBundleList | null;
  /** 목록 경로가 묶음 폴더가 없다고 답했다. 이때는 `list` 를 보이지 않는다. */
  readonly folderMissing: boolean;
  /** 목록 읽기가 실패하지 않았다. 값이 아직 없을 때만 "처음 읽는 중"으로 그린다. */
  readonly reading: boolean;
  /** 읽은 릴리스 정보. 아직 읽지 못했으면 null 이다. */
  readonly release: ReleaseInfo | null;
  /** 릴리스 정보 읽기가 실패하지 않았다. 값이 아직 없을 때만 "처음 읽는 중"으로 그린다. */
  readonly releaseReading: boolean;
  /** 머리 아래에 서는 알림 자리(읽지 못한 알림). */
  readonly notice?: ReactNode;
  readonly actions: DiagnosticActions;
  readonly onRefresh: () => void;
  /**
   * 열린 모양을 사진에 남기려는 견본이 args 로 준다. 사진 비교는 클릭하기 전의 그림이다. 화면(pages)은 쓰지 않는다.
   */
  readonly preview?: {
    /** 이 이름의 묶음 줄 끝 메뉴를 연 채 그린다. */
    readonly openMenuOf?: string;
    /** 묶음을 만드는 중인 모양으로 그린다(단추가 꺼지고 "점검하는 중입니다"가 선다). */
    readonly creating?: boolean;
    /** 묶음을 만들다 이 실패를 받은 모양으로 그린다. */
    readonly createFailure?: unknown;
    /** "명령으로 생성" 절을 편 채 그린다. */
    readonly commandOpen?: boolean;
  };
}

/** 삭제 창이 보일 값. 줄의 값을 화면이 쓰는 글자로 바꾼 것이다. */
function toDelete(bundle: DiagnosticBundle, timezone: string): BundleToDelete {
  const row = bundleRow(bundle, timezone);
  return { name: row.name, when: row.when, via: row.via, size: row.size };
}

export function SystemView({
  list,
  folderMissing,
  reading,
  release,
  releaseReading,
  notice,
  actions,
  onRefresh,
  preview,
}: SystemViewProps) {
  const bundlesHeadingId = useId();
  const commandHeadingId = useId();
  const [deleting, setDeleting] = useState<BundleToDelete | null>(null);
  const [creating, setCreating] = useState(false);
  const [createFailure, setCreateFailure] = useState<unknown>(preview?.createFailure ?? null);
  const [commandOpen, setCommandOpen] = useState(preview?.commandOpen === true);
  const createKind = createFailure === null ? null : createFailureKind(createFailure);
  // 만들다 폴더가 없다는 답을 받았어도 목록이 그렇게 답한 것과 같이 다룬다. 단추를 끄고 묶음 절에 폴더 알림을 세운다.
  const folderGone = folderMissing || createKind === "folder_unavailable";
  const shown = folderGone ? null : list;
  const timezone = list?.timezone ?? "";
  const busy = creating || preview?.creating === true;

  async function create(): Promise<void> {
    if (busy) {
      return;
    }
    setCreating(true);
    setCreateFailure(null);
    try {
      await actions.create();
    } catch (cause) {
      setCreateFailure(cause);
    } finally {
      setCreating(false);
    }
  }

  /** "새로 고침"은 생성이 남긴 알림도 걷는다. */
  function refresh(): void {
    setCreateFailure(null);
    onRefresh();
  }

  function showCommandSection(): void {
    setCommandOpen(true);
    document.getElementById(commandHeadingId)?.scrollIntoView({ block: "start" });
  }

  return (
    <>
      <ScreenHeader
        title="시스템"
        description={timezone === "" ? DESCRIPTION : `${DESCRIPTION} 시각은 ${timezone}입니다.`}
        action={
          <div className="flex flex-col items-start gap-2 wide:items-end">
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" onClick={refresh}>
                새로 고침
              </Button>
              <Button
                disabled={busy || folderGone}
                loading={busy}
                onClick={() => {
                  void create();
                }}
              >
                진단 묶음 생성
              </Button>
            </div>
            {busy ? <p className="text-small text-text-muted">{CREATING_NOTE}</p> : null}
          </div>
        }
      />
      {notice}
      {createKind === "timeout" ? (
        <Alert tone="warning" title={TIMEOUT_NOTICE.title}>
          <p>
            {TIMEOUT_NOTICE.body}{" "}
            <a
              href={`#${commandHeadingId}`}
              className="underline"
              onClick={(event) => {
                event.preventDefault();
                showCommandSection();
              }}
            >
              {TIMEOUT_NOTICE.link}
            </a>
          </p>
        </Alert>
      ) : null}
      {createKind === "in_progress" ? (
        <Alert tone="info" title={IN_PROGRESS_NOTICE.title}>
          {IN_PROGRESS_NOTICE.body}
        </Alert>
      ) : null}
      {createKind === "write_failed" ? (
        <Alert tone="danger" title={WRITE_FAILED_NOTICE.title}>
          {WRITE_FAILED_NOTICE.body}
        </Alert>
      ) : null}
      {createKind === "other" ? <CreateFailureAlert cause={createFailure} /> : null}
      <section aria-labelledby={bundlesHeadingId} className="flex flex-col gap-3">
        <div className="flex items-baseline gap-2">
          <h2 id={bundlesHeadingId} className="text-body font-semibold">
            진단 묶음
          </h2>
          {shown === null || shown.diagnostic_bundles.length === 0 ? null : (
            <span className="text-small text-text-muted">{`${String(shown.diagnostic_bundles.length)}개`}</span>
          )}
        </div>
        {folderGone ? (
          <Alert tone="warning" title="진단 묶음을 둘 폴더가 없습니다">
            compose.yaml을 새 배포 파일 묶음의 것으로 바꾸세요. 이미 바꿨다면 서버가 진단 묶음
            볼륨에 쓸 수 있는지 보세요.
          </Alert>
        ) : shown === null ? (
          reading ? (
            <Progress value={null} label="진단 묶음 목록을 읽는 중" />
          ) : null
        ) : shown.diagnostic_bundles.length === 0 ? (
          <EmptyBundles />
        ) : (
          <>
            {shown.latest === null ? null : (
              <DiagnosticResultBox latest={shown.latest} timezone={shown.timezone} />
            )}
            <DiagnosticBundleTable
              items={shown.diagnostic_bundles}
              timezone={shown.timezone}
              onDelete={(bundle) => {
                setDeleting(toDelete(bundle, shown.timezone));
              }}
              {...(preview?.openMenuOf === undefined ? {} : { openMenuOf: preview.openMenuOf })}
            />
            <p className="text-small text-text-muted">{retentionNote(shown.retention)}</p>
          </>
        )}
        <Alert tone="info" title="묶음을 보내기 전에">
          진단 묶음에는 점검 결과, 릴리스 번호와 계약 버전, 색인 상태, 원천의 동기화 기록, 검색
          지연, 비밀이 아닌 설정, 작업 대기열의 집계와 최근 30일의 로그인 기록(계정 이름과 접속
          주소)이 담깁니다. 질문 내용, 문서 본문, 원천의 설정, 비밀번호와 토큰과 서명 키는 담지
          않습니다. 묶음을 다른 사람에게 보내면 계정 이름과 접속 주소도 함께 나갑니다.
        </Alert>
      </section>
      <ReleaseSection release={release} reading={releaseReading} />
      <DiagnosticCommandSection
        headingId={commandHeadingId}
        open={commandOpen}
        onOpenChange={setCommandOpen}
      />
      {deleting === null ? null : (
        <DeleteDiagnosticBundleDialog
          bundle={deleting}
          onConfirm={() => actions.remove(deleting.name)}
          onClose={() => {
            setDeleting(null);
          }}
        />
      )}
    </>
  );
}

/** 만들다 문제 응답 모양의 다른 실패(위의 셋이 아닌 것)를 받았을 때의 알림. 다른 화면이 쓰는 실패 알림이다. */
function CreateFailureAlert({ cause }: { readonly cause: unknown }) {
  const text = describeFailure(cause);
  return (
    <FailureAlert title={CREATE_FAILED_TITLE} message={text.message} requestId={text.requestId} />
  );
}

/** 묶음이 하나도 없을 때의 빈 상태(보드 sys-empty). 아이콘은 Lucide `file-search` 를 같은 선(1.5px)으로 직접 그린다. */
function EmptyBundles() {
  return (
    <div className="flex flex-col items-start gap-3 rounded-l border border-border bg-bg-raised p-6">
      <span className="inline-flex text-text-muted">
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="shrink-0"
        >
          <path d="M14 2v4a2 2 0 0 0 2 2h4" vectorEffect="non-scaling-stroke" />
          <path
            d="M4.268 21a2 2 0 0 0 1.727 1H18a2 2 0 0 0 2-2V7l-5-5H6a2 2 0 0 0-2 2v3"
            vectorEffect="non-scaling-stroke"
          />
          <path d="m9 18-1.5-1.5" vectorEffect="non-scaling-stroke" />
          <circle cx="5" cy="14" r="3" vectorEffect="non-scaling-stroke" />
        </svg>
      </span>
      <div className="flex flex-col gap-1">
        <span className="text-body font-semibold">아직 진단 묶음이 없습니다</span>
        <span className="max-w-pane-max text-body text-text-muted">
          진단 묶음을 생성하면 지금 설치를 점검한 결과와 상태를 파일 하나로 묶어 여기에 남깁니다.
          문제를 알리거나 물을 때 이 파일을 함께 보내세요.
        </span>
      </div>
    </div>
  );
}
