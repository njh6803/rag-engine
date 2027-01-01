"use client";

// 폴더 고르기(admin 명세 "폴더 목록", 그려 둔 보드 src-create). 서버의 원천 폴더 아래를 한 단계씩 눌러 내려가며 폴더 하나를 고른다.
// 폴더마다 두 단추가 있다. 이름을 누르면 그 폴더를 고르고, 화살표를 누르면 그 안으로 들어가 그 폴더의 `path` 로 목록을 다시
// 읽는다. 다른 원천이 쓰는 폴더(`used_by`)는 그 원천의 이름과 함께 고르지도 들어가지도 못하고, 아래 어딘가를 다른 원천이 쓰는
// 폴더(`contains_used` 만 참)는 고르지는 못하지만 들어갈 수 있다. 폴더가 1000개를 넘어 `truncated` 이면 이름을 직접 적는 칸을
// 둔다. 그림이 폴더마다 보인 파일 개수는 서버가 주지 않아 보이지 않는다(명세 "화면 그림과 이 명세").
//
// 이 부품은 서버 요청을 모른다. 지금 보는 폴더와 읽은 결과는 쓰는 쪽(`useFolderBrowser`)이 주고, 고른 폴더는 쓰는 쪽이 든다.
import { Button, Progress, TextField } from "@rag-engine/ui";
import { describeFailure } from "../../api/failure";
import type { Folder } from "../../api/folders";
import { withSubjectParticle } from "../../format/korean";
import type { FolderListState } from "../../hooks/queries/sources/folders";
import { FailureAlert } from "../molecules/FailureAlert";
import { NavGlyph } from "../molecules/NavItem";

interface FolderPickerProps {
  /** 지금 보는 폴더. 빈 글자는 원천 폴더 자신이다. */
  readonly path: string;
  readonly state: FolderListState;
  /** 고른 폴더. 아직 고르지 않았으면 빈 글자다. */
  readonly selected: string;
  readonly disabled: boolean;
  readonly onOpen: (path: string) => void;
  readonly onSelect: (path: string) => void;
  readonly onReload: () => void;
}

const ROW_BUTTON =
  "flex min-h-row items-center gap-2 rounded-s px-2 py-1 text-left text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

function FolderGlyph() {
  return (
    <NavGlyph>
      <path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z" />
    </NavGlyph>
  );
}

function ChevronGlyph() {
  return (
    <NavGlyph>
      <path d="m9 18 6-6-6-6" />
    </NavGlyph>
  );
}

/** 지금 보는 폴더까지의 길. 원천 폴더에서 시작해 토막마다 누르면 그 폴더로 올라간다. */
function Trail({
  path,
  disabled,
  onOpen,
}: {
  readonly path: string;
  readonly disabled: boolean;
  readonly onOpen: (path: string) => void;
}) {
  const parts = path === "" ? [] : path.split("/");
  const link =
    "rounded-s px-1 text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring disabled:text-text-disabled";
  return (
    <nav
      aria-label="폴더 위치"
      className="flex flex-wrap items-center gap-1 border-b border-border bg-bg-raised px-3 py-2 text-small"
    >
      {parts.length === 0 ? (
        <span aria-current="location" className="text-text-muted">
          원천 폴더
        </span>
      ) : (
        <button
          type="button"
          disabled={disabled}
          onClick={() => {
            onOpen("");
          }}
          className={link}
        >
          원천 폴더
        </button>
      )}
      {parts.map((part, index) => {
        const target = parts.slice(0, index + 1).join("/");
        const last = index === parts.length - 1;
        return (
          <span key={target} className="flex items-center gap-1">
            <span aria-hidden="true" className="text-text-muted">
              /
            </span>
            {last ? (
              <span aria-current="location" className="font-mono text-mono">
                {part}
              </span>
            ) : (
              <button
                type="button"
                disabled={disabled}
                onClick={() => {
                  onOpen(target);
                }}
                className={`${link} font-mono text-mono`}
              >
                {part}
              </button>
            )}
          </span>
        );
      })}
    </nav>
  );
}

interface RowProps {
  readonly folder: Folder;
  readonly chosen: boolean;
  readonly disabled: boolean;
  readonly onOpen: (path: string) => void;
  readonly onSelect: (path: string) => void;
}

function FolderRow({ folder, chosen, disabled, onOpen, onSelect }: RowProps) {
  const usedBy = folder.used_by;
  const taken = usedBy !== null;
  const note = taken
    ? `${withSubjectParticle(usedBy)} 씁니다`
    : folder.contains_used
      ? "아래 폴더를 다른 원천이 씁니다"
      : null;
  const dim = folder.selectable ? "" : " text-text-disabled";
  // 막힌 단추 위에서는 바탕이 바뀌지 않는다.
  const chooseHover = disabled || !folder.selectable ? "" : " hover:bg-bg-hover";
  const openHover = disabled || taken ? "" : " hover:bg-bg-hover";
  return (
    <li className="flex items-center gap-1">
      <button
        type="button"
        disabled={disabled || !folder.selectable}
        aria-pressed={folder.selectable ? chosen : undefined}
        onClick={() => {
          onSelect(folder.path);
        }}
        className={`${ROW_BUTTON} min-w-0 flex-1${chooseHover}${chosen ? " bg-bg-selected" : ""}${dim}`}
      >
        <FolderGlyph />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate font-mono text-mono">{folder.name}</span>
          {note === null ? null : <span className="text-small">{note}</span>}
        </span>
        {chosen ? <span className="text-small font-medium text-accent">골랐음</span> : null}
      </button>
      <button
        type="button"
        aria-label={`${folder.name} 안으로 들어가기`}
        disabled={disabled || taken}
        onClick={() => {
          onOpen(folder.path);
        }}
        className={`${ROW_BUTTON} justify-center${openHover}${taken ? " text-text-disabled" : " text-text-muted"}`}
      >
        <ChevronGlyph />
      </button>
    </li>
  );
}

function List({ path, state, selected, disabled, onOpen, onSelect, onReload }: FolderPickerProps) {
  if (state.status === "loading") {
    return (
      <div className="p-3">
        <Progress value={null} label="폴더를 읽는 중" />
      </div>
    );
  }
  if (state.status === "failed") {
    const { message, requestId } = describeFailure(state.failure);
    return (
      <div className="p-3">
        <FailureAlert title="폴더 목록을 읽지 못했습니다" message={message} requestId={requestId}>
          <div className="pt-2">
            <Button variant="secondary" onClick={onReload}>
              다시 읽기
            </Button>
          </div>
        </FailureAlert>
      </div>
    );
  }
  const { source_folders: folders, truncated } = state.list;
  return (
    <>
      {folders.length === 0 ? (
        <p className="p-3 text-body text-text-muted">이 폴더 아래에 폴더가 없습니다.</p>
      ) : (
        <div
          role="region"
          aria-label="폴더 목록"
          tabIndex={0}
          className="max-h-folder-list-max overflow-y-auto p-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
        >
          <ul className="m-0 flex list-none flex-col p-0">
            {folders.map((folder) => (
              <FolderRow
                key={folder.path}
                folder={folder}
                chosen={selected === folder.path}
                disabled={disabled}
                onOpen={onOpen}
                onSelect={onSelect}
              />
            ))}
          </ul>
        </div>
      )}
      {truncated ? (
        <div className="flex flex-col gap-2 border-t border-border p-3">
          <p className="text-small text-text-muted">
            폴더가 많아 1000개까지만 보입니다. 이름을 직접 적으세요.
          </p>
          <TextField
            label="폴더 이름"
            value={selected}
            disabled={disabled}
            placeholder={path === "" ? "contracts" : `${path}/contracts`}
            help="원천 폴더 아래의 경로를 적습니다. 하위 폴더는 빗금(/)으로 잇습니다."
            onChange={onSelect}
          />
        </div>
      ) : null}
    </>
  );
}

export function FolderPicker(props: FolderPickerProps) {
  return (
    <div className="flex flex-col gap-2">
      <div
        role="group"
        aria-label="폴더 고르기"
        className="overflow-hidden rounded-m border border-border-control"
      >
        <Trail path={props.path} disabled={props.disabled} onOpen={props.onOpen} />
        <List {...props} />
      </div>
      <p className="text-small text-text-muted">
        한 폴더는 원천 하나만 씁니다. 이름을 누르면 고르고, 화살표를 누르면 그 안의 폴더로
        들어갑니다.
      </p>
      <p className="text-body">
        {props.selected === "" ? (
          <span className="text-text-muted">고른 폴더가 없습니다.</span>
        ) : (
          <>
            고른 폴더 <span className="font-mono text-mono">{props.selected}</span>
          </>
        )}
      </p>
    </div>
  );
}
