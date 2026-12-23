"use client";

// 파일 올리기 창(admin 명세 "화면", 보드 doc-upload). 파일을 끌어다 놓거나 골라 받는다. 파일마다 올리는 중, 받음, 받지 않음(까닭)이
// 보이고, 너무 크거나 지원하지 않는 형식은 보내기 전에 거절한다. 서버의 413과 415도 그 파일의 자리에 같은 모양으로 보인다.
// 요청과 상태의 순서는 pages 가 `useUploadQueue` 로 들고 이 부품은 받은 것을 그린다.
//
// 보드는 "창을 닫아도 올리기는 이어집니다"라고 적었지만 명세가 달리 정했다(올리는 도중 창을 닫으면 보내던 요청을 끊고 남은 파일은
// 보내지 않는다). 안내 글은 명세를 따른다.
import { Button, Icon, Progress } from "@rag-engine/ui";
import { type DragEvent, useRef, useState } from "react";
import type { Group } from "../../api/groups";
import { unsearchableWarning } from "../../format/groups";
import type { UploadItem } from "../../hooks/queries/documents";
import { StateBadge } from "../atoms/StateBadge";
import { Modal } from "../molecules/Modal";
import { SelectField, type SelectOption } from "../molecules/SelectField";

interface UploadDialogProps {
  readonly items: readonly UploadItem[];
  /** 올리는 중이거나 차례를 기다리는 파일이 있다. */
  readonly active: boolean;
  /** 올릴 수 있는 크기의 상한(MB). */
  readonly maxUploadMb: number;
  /** 고를 수 있는 그룹. 아직 읽지 못했으면 null 이고, 그동안 서버가 기본 그룹에 넣는다. */
  readonly groups: readonly Group[] | null;
  /** 올릴 문서가 들어갈 그룹의 UUID. */
  readonly group: string | null;
  readonly onGroup: (group: string) => void;
  readonly onPick: (files: readonly File[]) => void;
  readonly onClose: () => void;
}

/** 파일 크기를 사람이 읽는 말로. 1MB 보다 작으면 KB, 아니면 소수 첫째 자리까지의 MB 다. */
export function sizeText(bytes: number): string {
  const mib = bytes / (1024 * 1024);
  if (mib < 1) {
    return `${String(Math.max(1, Math.round(bytes / 1024)))}KB`;
  }
  return `${mib.toFixed(1)}MB`;
}

/** 창을 닫아 끊긴 파일의 안내. 보내던 파일은 서버가 받았는지 알 수 없으므로 문서 목록을 먼저 보게 한다. */
function interruptedText(mayHaveArrived: boolean): string {
  return mayHaveArrived
    ? "창을 닫아 끊었습니다. 서버가 이미 받았을 수 있으니 문서 목록을 확인한 뒤 다시 올리세요."
    : "창을 닫아 올리지 못했습니다. 다시 올리려면 파일을 고르세요.";
}

function FileRow({ item }: { readonly item: UploadItem }) {
  const { state } = item;
  const name = <span className="min-w-0 text-body wrap-anywhere">{item.name}</span>;
  const size = (
    <span className="shrink-0 font-mono text-mono text-small text-text-muted">
      {sizeText(item.size)}
    </span>
  );
  if (state.kind === "uploading") {
    return (
      <li className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          {name}
          {size}
        </div>
        <Progress label={`${item.name} 올리는 중`} />
      </li>
    );
  }
  if (state.kind === "waiting") {
    return (
      <li className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 flex-col gap-1">
          {name}
          <span className="text-small text-text-muted">앞 파일이 끝나면 올립니다.</span>
        </span>
        {size}
      </li>
    );
  }
  if (state.kind === "received") {
    return (
      <li className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 flex-col gap-1">
          <span className="flex items-center gap-2">
            {name}
            {size}
          </span>
          <span className="text-small text-text-muted">올렸습니다. 차례가 오면 수집합니다.</span>
        </span>
        <StateBadge state="pending" />
      </li>
    );
  }
  const rejected = state.kind === "rejected";
  return (
    <li className="flex items-start gap-2">
      <span className={`shrink-0 ${rejected ? "text-danger" : "text-text-muted"}`}>
        <Icon
          name={rejected ? "circle-x" : "circle-minus"}
          size="16"
          label={rejected ? "받지 않음" : "올리지 못함"}
        />
      </span>
      <span className="flex min-w-0 flex-col gap-1">
        <span className="flex flex-wrap items-center gap-2">
          {name}
          {size}
        </span>
        <span className="text-small text-text-muted">
          {rejected ? state.reason : interruptedText(state.mayHaveArrived)}
        </span>
      </span>
    </li>
  );
}

/**
 * 그룹 고르기 칸과 그 아래의 안내. 칸의 첫 선택은 기본 그룹이다. 고른 그룹이 어느 지식베이스에도 들지 않았으면 올린 문서가 검색되지
 * 않는다는 경고를 칸 아래에 보인다. 올리는 동안에는 바꾸지 못한다(이미 보낸 파일의 그룹과 어긋나지 않게 한다).
 */
function GroupField({
  groups,
  group,
  disabled,
  onGroup,
}: {
  readonly groups: readonly Group[] | null;
  readonly group: string | null;
  readonly disabled: boolean;
  readonly onGroup: (group: string) => void;
}) {
  const options: readonly SelectOption[] =
    groups === null
      ? [{ value: "", label: "기본 그룹" }]
      : groups.map((entry) => ({
          value: entry.id,
          label: entry.is_default ? `${entry.name} (기본)` : entry.name,
        }));
  const chosen = groups?.find((entry) => entry.id === group) ?? null;
  const warning = chosen === null ? null : unsearchableWarning(chosen);
  return (
    <div className="flex flex-col gap-2">
      <SelectField
        label="그룹"
        value={group ?? ""}
        options={options}
        disabled={disabled || groups === null}
        help="올린 문서가 들어갈 그룹입니다. 이 그룹이 든 지식베이스에서 검색됩니다."
        onChange={onGroup}
      />
      {warning === null ? null : (
        <p className="flex items-start gap-2 text-small text-text">
          <span className="shrink-0 text-warning">
            <Icon name="triangle-alert" size="16" />
          </span>
          {warning}
        </p>
      )}
    </div>
  );
}

export function UploadDialog({
  items,
  active,
  maxUploadMb,
  groups,
  group,
  onGroup,
  onPick,
  onClose,
}: UploadDialogProps) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  function drop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setDragging(false);
    if (!active) {
      onPick(Array.from(event.dataTransfer.files));
    }
  }

  const picker = (
    <>
      <input
        ref={input}
        type="file"
        multiple
        accept=".pdf,.docx,.hwpx"
        aria-label="올릴 파일"
        tabIndex={-1}
        className="sr-only"
        onChange={(event) => {
          onPick(Array.from(event.currentTarget.files ?? []));
          event.currentTarget.value = "";
        }}
      />
      <Button
        variant="secondary"
        disabled={active}
        onClick={() => {
          input.current?.click();
        }}
      >
        {items.length === 0 ? "파일 고르기" : "다른 파일 고르기"}
      </Button>
    </>
  );

  return (
    <Modal title="파일 올리기" onClose={onClose}>
      <div
        className="flex flex-col gap-4"
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => {
          setDragging(false);
        }}
        onDrop={drop}
      >
        <GroupField groups={groups} group={group} disabled={active} onGroup={onGroup} />
        {items.length === 0 ? (
          <div
            data-testid="drop-zone"
            className={`flex flex-col items-center gap-3 rounded-m border border-dashed px-4 py-8 text-center ${dragging ? "border-accent bg-bg-hover" : "border-border-control bg-bg"}`}
          >
            <span className="text-text-muted">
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
              >
                <path
                  d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"
                  vectorEffect="non-scaling-stroke"
                />
                <polyline points="17 8 12 3 7 8" vectorEffect="non-scaling-stroke" />
                <line x1="12" x2="12" y1="3" y2="15" vectorEffect="non-scaling-stroke" />
              </svg>
            </span>
            <span className="text-body">파일을 여기에 끌어 놓으세요</span>
            {picker}
          </div>
        ) : (
          <>
            <ul className="m-0 flex list-none flex-col gap-3 p-0" aria-label="올리는 파일 목록">
              {items.map((item) => (
                <FileRow key={item.id} item={item} />
              ))}
            </ul>
            <div className="flex justify-end">{picker}</div>
          </>
        )}
        <p className="text-small text-text-muted">
          {items.length === 0 ? (
            <>
              PDF, DOCX, HWPX 파일을 하나에 {maxUploadMb}MB까지 받습니다. 올린 문서는 원천{" "}
              <span className="font-mono text-mono">upload</span>에 들어갑니다.
            </>
          ) : (
            "창을 닫으면 올리던 파일은 끊기고 남은 파일은 올리지 않습니다. 올린 문서의 상태는 문서 목록에서 봅니다."
          )}
        </p>
      </div>
    </Modal>
  );
}
