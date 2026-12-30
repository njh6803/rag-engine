// 평가 세트 탭의 본문(eval-screen 명세 "화면", 그려 둔 보드 eval-sets, eval-empty). 세트가 있으면 표와 "50건 더 보기", 없으면
// 안내와 CSV 올리기, 직접 입력, 양식 내려받기다. 아직 읽은 값이 없으면(`sets` 가 null) 읽는 중이거나(`reading`) 읽지 못한 채다. 읽지 못한 알림은 화면
// (pages)이 그린다. 서버 요청은 모르고 처리기로 받는다.

import { Button, Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { exportPath, type EvaluationSetRow } from "../../api/evaluations";
import { exportFileName, TEMPLATE_FILE_NAME, templateHref } from "../../format/evaluationCsv";
import { count, monthDayTime } from "../../format/time";
import { startDownload } from "../molecules/DownloadLink";
import { MoreRows } from "../molecules/MoreRows";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { EvaluationMenu } from "./EvaluationMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2";

interface EvaluationSetsViewProps {
  readonly sets: readonly EvaluationSetRow[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 읽지 않은 줄이 더 있는가. */
  readonly hasMore: boolean;
  /** 다음 쪽을 읽는 중이다. */
  readonly loadingMore: boolean;
  /** 다음 쪽을 읽지 못한 까닭. 실패가 없으면 null 이다. */
  readonly moreFailure: unknown;
  /** 메뉴를 처음부터 연 채 그릴 세트의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onMore: () => void;
  readonly onCreate: () => void;
  /** 새 세트를 CSV 로 올린다. */
  readonly onUpload: () => void;
  readonly onUploadAgain: (set: EvaluationSetRow) => void;
  readonly onDelete: (set: EvaluationSetRow) => void;
  /** 그 세트를 골라 둔 평가 시작 창을 연다. */
  readonly onStart: (set: EvaluationSetRow) => void;
}

export function EvaluationSetsView({
  sets,
  reading,
  hasMore,
  loadingMore,
  moreFailure,
  openMenuOf,
  onMore,
  onCreate,
  onUpload,
  onUploadAgain,
  onDelete,
  onStart,
}: EvaluationSetsViewProps) {
  if (sets === null) {
    return reading ? <Progress value={null} label="평가 세트를 읽는 중" /> : null;
  }
  if (sets.length === 0) {
    return (
      <div className="flex flex-col items-start gap-4 rounded-l border border-border bg-bg-raised p-6">
        <h2 className="text-body font-semibold">아직 평가 세트가 없습니다</h2>
        <p className="text-body text-text-muted">
          평가 세트는 질의와, 그 질의가 찾아야 하는 문서를 모아 둔 것입니다. 자주 받는 질문 열
          건쯤으로 시작해도 검색이 나아졌는지 견줄 수 있습니다.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" onClick={onUpload}>
            CSV 올리기
          </Button>
          <Button variant="secondary" onClick={onCreate}>
            화면에서 한 건씩 입력하기
          </Button>
        </div>
        <a
          href={templateHref()}
          download={TEMPLATE_FILE_NAME}
          className="text-small text-accent hover:text-text"
        >
          CSV 양식 내려받기
        </a>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <ScrollRegion label="평가 세트 표">
        <table aria-label="평가 세트" className="w-full border-collapse text-table">
          <thead>
            <tr className="border-b border-border bg-bg">
              <th scope="col" className={`${HEAD} text-left`}>
                평가 세트
              </th>
              <th scope="col" className={`${HEAD} text-right`}>
                질의
              </th>
              <th scope="col" className={`${HEAD} text-left`}>
                확인 필요
              </th>
              <th scope="col" className={`${HEAD} text-left`}>
                돌린 지식베이스
              </th>
              <th scope="col" className={`${HEAD} text-left`}>
                수정한 때
              </th>
              <th scope="col" className="relative w-0 px-3">
                <span className="sr-only">메뉴</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {sets.map((set) => (
              <tr key={set.id} className="border-b border-border last:border-b-0">
                <td className={CELL}>
                  <div className="flex flex-col">
                    <Link
                      href={`/evaluations/sets/${set.id}`}
                      className="text-accent wrap-anywhere hover:text-text"
                    >
                      {set.name}
                    </Link>
                    {set.description === "" ? null : (
                      <span className="text-small text-text-muted wrap-anywhere">
                        {set.description}
                      </span>
                    )}
                  </div>
                </td>
                <td className={`${CELL} text-right`}>
                  <span className="font-mono text-mono">{count(set.query_count)}</span>
                </td>
                <td className={`${CELL} whitespace-nowrap`}>
                  {set.needs_check_count === 0 ? (
                    <span className="text-text-muted">없음</span>
                  ) : (
                    <span className="inline-flex items-center gap-1">
                      <span className="inline-flex text-warning">
                        <Icon name="triangle-alert" size="14" />
                      </span>
                      <span>{`${count(set.needs_check_count)}건`}</span>
                    </span>
                  )}
                </td>
                <td className={CELL}>
                  {set.evaluated_knowledge_bases.length === 0 ? (
                    <span className="text-text-muted">돌린 적 없음</span>
                  ) : (
                    <span className="wrap-anywhere">
                      {set.evaluated_knowledge_bases.map((line) => line.name).join(", ")}
                    </span>
                  )}
                </td>
                <td className={`${CELL} whitespace-nowrap`}>
                  <span className="font-mono text-mono">{monthDayTime(set.modified_at)}</span>
                </td>
                <td className="px-3 text-right">
                  <EvaluationMenu
                    label={`${set.name} 동작`}
                    initiallyOpen={set.name === openMenuOf}
                    items={[
                      {
                        label: "이 세트로 평가 시작",
                        onSelect: () => {
                          onStart(set);
                        },
                      },
                      {
                        label: "CSV로 내려받기",
                        onSelect: () => {
                          startDownload(exportPath(set.id), exportFileName(set.name));
                        },
                      },
                      {
                        label: "CSV 다시 올리기",
                        onSelect: () => {
                          onUploadAgain(set);
                        },
                      },
                      {
                        label: "평가 세트 삭제",
                        danger: true,
                        onSelect: () => {
                          onDelete(set);
                        },
                      },
                    ]}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
      {hasMore ? (
        <MoreRows
          failure={moreFailure}
          failureTitle="평가 세트를 더 읽지 못했습니다"
          loading={loadingMore}
          onMore={onMore}
        />
      ) : null}
      <p className="text-small text-text-muted">
        확인 필요는 기대 근거가 지금 문서와 맞지 않는 질의의 수입니다. 그런 질의는 지표에서
        빠집니다.
      </p>
    </div>
  );
}
