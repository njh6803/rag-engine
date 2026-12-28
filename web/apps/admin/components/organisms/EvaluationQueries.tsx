// 평가 세트의 질의 목록(eval-screen 명세 "화면"의 "평가 세트", 그려 둔 보드 set). 거르기(문체, 꼬리표, 기대 근거의 방식, 확인
// 필요만), 표, "50건 더 보기" 다. 문서는 원천 이름과 키로 보이고, 지금 있는 문서만 누를 수 있다. 서버 요청은 모르고 처리기로
// 받는다.

import { Button, Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import type { EvaluationQuery, QueryFilter } from "../../api/evaluations";
import {
  isEvidenceKind,
  isQueryStyle,
  KIND_LABEL,
  methodLabel,
  problemSentence,
  shownEvidence,
  STYLE_LABEL,
  STYLE_OPTIONS,
} from "../../format/evaluations";
import { count } from "../../format/time";
import { MoreRows } from "../molecules/MoreRows";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { SelectField } from "../molecules/SelectField";
import { EvaluationMenu } from "./EvaluationMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2 align-top";

// 꼬리표의 고르기 칸은 값이 글자다. 꼬리표에는 쉼표를 쓸 수 없어, 쉼표 하나는 어느 꼬리표와도 겹치지 않는 "꼬리표 없음" 이다.
const UNTAGGED = ",";

interface EvaluationQueriesProps {
  /** 세트의 질의 수. */
  readonly total: number;
  /** 세트에 쓰인 꼬리표. */
  readonly tags: readonly string[];
  /** 확인이 필요한 질의의 수. */
  readonly needsCheckCount: number;
  /** 확인 필요 까닭을 대어 본 지식베이스의 이름. */
  readonly knowledgeBase: string | null;
  readonly filter: QueryFilter;
  /** 보일 질의. 아직 읽지 못했으면 null 이다. */
  readonly queries: readonly EvaluationQuery[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  readonly hasMore: boolean;
  readonly loadingMore: boolean;
  /** 다음 쪽을 읽지 못한 까닭. 실패가 없으면 null 이다. */
  readonly moreFailure: unknown;
  /** 메뉴를 처음부터 연 채 그릴 질의의 글. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onFilter: (filter: QueryFilter) => void;
  readonly onMore: () => void;
  readonly onAdd: () => void;
  readonly onEdit: (query: EvaluationQuery) => void;
  readonly onDelete: (query: EvaluationQuery) => void;
}

function EvidenceLines({
  query,
  knowledgeBase,
}: {
  readonly query: EvaluationQuery;
  readonly knowledgeBase: string | null;
}) {
  const { shown, hidden } = shownEvidence(query.evidence);
  return (
    <ul className="m-0 flex min-w-cell-max list-none flex-col gap-2 p-0">
      {shown.map((line, index) => (
        <li key={`${line.source}/${line.key}/${String(index)}`} className="flex flex-col">
          <span className="wrap-anywhere">
            {line.source},{" "}
            {line.document_id === null ? (
              <span>{line.key}</span>
            ) : (
              <Link href={`/documents/${line.document_id}`} className="text-accent hover:text-text">
                {line.key}
              </Link>
            )}
          </span>
          <span className="text-small text-text-muted">
            {index === 0 && hidden > 0
              ? `${methodLabel(line)}, 외 ${String(hidden)}곳`
              : methodLabel(line)}
          </span>
          {line.problem === null ? null : (
            <span className="flex items-center gap-1 text-small">
              <span className="inline-flex text-warning">
                <Icon name="triangle-alert" size="14" />
              </span>
              <span>{problemSentence(line.problem, knowledgeBase)}</span>
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function Filters({
  tags,
  filter,
  needsCheckCount,
  onFilter,
}: Pick<EvaluationQueriesProps, "tags" | "filter" | "needsCheckCount" | "onFilter">) {
  // 주소의 꼬리표가 세트에 없어도(그사이 지워졌다) 고른 채로 보인다.
  const names = filter.tag === null || tags.includes(filter.tag) ? tags : [filter.tag, ...tags];
  return (
    <div className="flex flex-wrap items-center gap-3">
      <SelectField
        label="문체"
        hideLabel
        value={filter.style ?? ""}
        options={[{ value: "", label: "모든 문체" }, ...STYLE_OPTIONS]}
        onChange={(value) => {
          onFilter({ ...filter, style: isQueryStyle(value) ? value : null });
        }}
      />
      <SelectField
        label="꼬리표"
        hideLabel
        value={filter.untagged ? UNTAGGED : (filter.tag ?? "")}
        options={[
          { value: "", label: "모든 꼬리표" },
          ...names.map((tag) => ({ value: tag, label: tag })),
          { value: UNTAGGED, label: "꼬리표 없음" },
        ]}
        onChange={(value) => {
          const untagged = value === UNTAGGED;
          onFilter({ ...filter, untagged, tag: untagged || value === "" ? null : value });
        }}
      />
      <SelectField
        label="기대 근거"
        hideLabel
        value={filter.kind ?? ""}
        options={[
          { value: "", label: "모든 방식" },
          { value: "passage", label: KIND_LABEL.passage },
          { value: "page", label: KIND_LABEL.page },
          { value: "document", label: KIND_LABEL.document },
        ]}
        onChange={(value) => {
          onFilter({ ...filter, kind: isEvidenceKind(value) ? value : null });
        }}
      />
      <label className="flex items-center gap-2 text-body">
        <input
          type="checkbox"
          checked={filter.needsCheck}
          onChange={(event) => {
            onFilter({ ...filter, needsCheck: event.currentTarget.checked });
          }}
        />
        {needsCheckCount === 0
          ? "확인 필요만 보기"
          : `확인 필요만 보기 (${count(needsCheckCount)}건)`}
      </label>
    </div>
  );
}

function QueryTable({
  queries,
  knowledgeBase,
  openMenuOf,
  onEdit,
  onDelete,
}: Pick<EvaluationQueriesProps, "knowledgeBase" | "openMenuOf" | "onEdit" | "onDelete"> & {
  readonly queries: readonly EvaluationQuery[];
}) {
  // 질의와 기대 근거는 글자 사이에서도 줄이 바뀔 수 있어, 최소 폭이 없으면 좁은 화면에서 한 글자 폭으로 눌린다. 좁은 화면에서는
  // 표가 가로로 밀린다.
  return (
    <ScrollRegion label="질의 표">
      <table aria-label="질의" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={`${HEAD} text-left`}>
              질의
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              문체
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              꼬리표
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              기대 근거
            </th>
            <th scope="col" className="relative w-0 px-3">
              <span className="sr-only">메뉴</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {queries.map((query) => (
            <tr key={query.id} className="border-b border-border last:border-b-0">
              <td className={CELL}>
                <button
                  type="button"
                  onClick={() => {
                    onEdit(query);
                  }}
                  className="min-w-cell-min text-left break-keep text-accent wrap-anywhere hover:text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
                >
                  {query.query}
                </button>
              </td>
              <td className={`${CELL} whitespace-nowrap`}>
                <span className="inline-flex items-center gap-2">
                  <span>{STYLE_LABEL[query.style]}</span>
                  {query.style_auto ? (
                    <span className="rounded-s border border-border px-2 text-small text-text-muted">
                      자동
                    </span>
                  ) : null}
                </span>
              </td>
              <td className={CELL}>
                {query.tags.length === 0 ? (
                  <span className="text-text-muted">없음</span>
                ) : (
                  <span className="wrap-anywhere">{query.tags.join(", ")}</span>
                )}
              </td>
              <td className={CELL}>
                <EvidenceLines query={query} knowledgeBase={knowledgeBase} />
              </td>
              <td className="px-3 py-2 text-right align-top">
                <EvaluationMenu
                  label={`${query.query} 동작`}
                  initiallyOpen={query.query === openMenuOf}
                  items={[
                    {
                      label: "수정",
                      onSelect: () => {
                        onEdit(query);
                      },
                    },
                    {
                      label: "삭제",
                      danger: true,
                      onSelect: () => {
                        onDelete(query);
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
  );
}

function isFiltered(filter: QueryFilter): boolean {
  return (
    filter.style !== null ||
    filter.tag !== null ||
    filter.untagged ||
    filter.kind !== null ||
    filter.needsCheck
  );
}

export function EvaluationQueries(props: EvaluationQueriesProps) {
  const { total, filter, queries, reading, hasMore, loadingMore, onMore, onAdd } = props;
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-2">
          <h2 className="text-body font-semibold">질의</h2>
          <span className="text-body text-text-muted">{`${count(total)}건`}</span>
        </div>
        <Button variant="primary" onClick={onAdd}>
          질의 추가
        </Button>
      </div>
      <Filters
        tags={props.tags}
        filter={filter}
        needsCheckCount={props.needsCheckCount}
        onFilter={props.onFilter}
      />
      {queries === null ? (
        reading ? (
          <Progress value={null} label="질의를 읽는 중" />
        ) : null
      ) : queries.length === 0 ? (
        <p className="text-body text-text-muted">
          {isFiltered(filter)
            ? "거른 조건에 맞는 질의가 없습니다."
            : "아직 질의가 없습니다. 질의를 추가하세요."}
        </p>
      ) : (
        <QueryTable
          queries={queries}
          knowledgeBase={props.knowledgeBase}
          openMenuOf={props.openMenuOf}
          onEdit={props.onEdit}
          onDelete={props.onDelete}
        />
      )}
      {hasMore ? (
        <MoreRows
          failure={props.moreFailure}
          failureTitle="질의를 더 읽지 못했습니다"
          loading={loadingMore}
          onMore={onMore}
        />
      ) : null}
      <p className="text-small text-text-muted">
        자동은 서버가 추정해 채운 문체입니다. 질의를 열어 바꾸면 표시가 사라집니다.
      </p>
    </section>
  );
}
