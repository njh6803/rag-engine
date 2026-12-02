// 운영자 계정 목록 화면의 본문(admin 명세 "계정 관리", 그려 둔 보드 fx-accounts). 화면 머리(제목, 계정 수, 새로 고침과 계정
// 만들기), 비활성 계정도 보는 스위치, 계정 표가 위에서 아래로 서고, 줄 끝의 메뉴가 부르는 창 셋(비밀번호 링크, 계정 만들기,
// 비활성 확인)을 이 부품이 연다. 창은 하나만 열린다.
//
// 열은 계정 이름, 단계, 상태, 만든 시각, 동작이다. 상태 글자는 활성, 비활성, 비밀번호 미설정이고 잠김은 그 옆에 겹쳐 서는
// 표지와 풀리는 시각이다. 비활성 계정은 기본으로 숨고 스위치를 켜면 보인다. 줄 끝의 메뉴는 계정마다 다르다. 시스템 관리자의
// 줄에는 메뉴가 없고 잠겼을 때만 "잠금 풀기"가 선다. 비활성 계정에는 "활성으로 바꾸기"만 있다. 그 밖의 계정에는 "비밀번호 링크
// 만들기", 잠겼으면 "잠금 풀기", "비활성으로 바꾸기"가 있다.
//
// 이 부품은 서버 요청을 모른다. 쓰기는 `actions` 로, 지금 시각과 링크 주소를 짓는 일은 props 로 받는다. 아직 읽은 값이 없으면
// (`accounts` 가 null) 읽는 중 표시만 그린다. 읽지 못한 알림은 화면(pages)이 `notice` 로 넘긴다.
import {
  AccountStatusBadge,
  type AccountStatusBadgeStatus,
  Button,
  IconButton,
  Progress,
  Switch,
} from "@rag-engine/ui";
import { type ReactNode, useId, useLayoutEffect, useState } from "react";
import type { AccountCreation, AccountRow, IssuedLink } from "../../api/accounts";
import { describeFailure } from "../../api/failure";
import { clock, count, dateTime } from "../../format/time";
import { type PopupMenu, usePopupMenu } from "../../hooks/usePopupMenu";
import { FailureAlert } from "../molecules/FailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { CreateAccountDialog } from "./CreateAccountDialog";
import { DisableAccountDialog } from "./DisableAccountDialog";
import { PasswordLinkDialog } from "./PasswordLinkDialog";

/** 단계의 화면 이름. 계약의 값 둘에 하나씩 맞는다. */
const TIER_LABEL = {
  system_admin: "시스템 관리자",
  admin: "관리자",
} as const satisfies Record<AccountRow["tier"], string>;

/** 계정 상태가 잇는 배지의 상태. 잠김은 상태가 아니라 위에 더하는 표지라 여기 없다. */
const BADGE = {
  active: "active",
  disabled: "inactive",
  password_unset: "password-unset",
} as const satisfies Record<AccountRow["state"], AccountStatusBadgeStatus>;

const HEAD = "h-row whitespace-nowrap px-3 text-left text-small font-medium text-text-muted";
const CELL = "px-3";

/** 열린 메뉴가 화면의 오른쪽 가장자리에서 떨어지는 최소 거리(px). */
const MENU_MARGIN = 8;

const MENU_ITEM =
  "flex h-control items-center rounded-s px-3 text-left whitespace-nowrap text-body text-text hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring aria-disabled:cursor-not-allowed aria-disabled:text-text-disabled";

/** 줄 끝의 메뉴가 부르는 쓰기. 응답 뒤에 목록을 다시 읽는 것은 훅의 일이다. */
export interface AccountListActions {
  readonly create: (name: string) => Promise<AccountCreation>;
  readonly issueLink: (name: string) => Promise<IssuedLink>;
  readonly enable: (name: string) => Promise<void>;
  readonly disable: (name: string) => Promise<void>;
  readonly unlock: (name: string) => Promise<void>;
}

interface AccountListProps {
  /** 읽은 계정들(비활성도 든다). 아직 읽지 못했으면 null 이다. */
  readonly accounts: readonly AccountRow[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 머리 아래에 서는 알림 자리(읽지 못한 알림). */
  readonly notice?: ReactNode;
  /** 마지막으로 읽은 때. 잠김이 풀렸는지 가르는 기준이다. */
  readonly now: Date;
  /** 지금 로그인한 계정의 이름. 그 줄에 "지금 계정"이 붙는다. */
  readonly currentName: string;
  /** 로그인이 길어야 몇 분 안에 끊기는지. 비활성으로 바꾸기 창의 첫 줄에 든다. */
  readonly tokenMinutes: number;
  readonly actions: AccountListActions;
  /** 토큰으로 비밀번호 링크의 주소를 짓는다. 이 관리 화면의 출처가 든다. */
  readonly addressOf: (token: string) => string;
  /** 머리의 "새로 고침". */
  readonly onRefresh: () => void;
  /**
   * 열린 모양을 사진에 남기려는 견본이 args 로 준다. 사진 비교는 클릭하기 전의 그림이다. 화면(pages)은 쓰지 않는다.
   */
  readonly preview?: {
    /** 비활성 계정도 보인 채 그린다. */
    readonly showInactive?: boolean;
    /** 이 이름의 줄 끝 메뉴를 연 채 그린다. */
    readonly openMenuOf?: string;
  };
}

/** 지금 열려 있는 창. 하나만 열린다. */
type Dialog =
  | { readonly kind: "create" }
  | { readonly kind: "link"; readonly link: IssuedLink }
  | { readonly kind: "disable"; readonly name: string };

function isLocked(row: AccountRow, now: Date): boolean {
  return row.locked_until !== null && new Date(row.locked_until).getTime() > now.getTime();
}

export function AccountList({
  accounts,
  reading,
  notice,
  now,
  currentName,
  tokenMinutes,
  actions,
  addressOf,
  onRefresh,
  preview,
}: AccountListProps) {
  const [showInactive, setShowInactive] = useState(preview?.showInactive ?? false);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [working, setWorking] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  /** 메뉴에서 고른 일을 한다. 하는 동안 다른 메뉴 일은 받지 않고, 실패하면 목록 위에 알린다. */
  async function run(request: () => Promise<void>): Promise<void> {
    if (working) {
      return;
    }
    setWorking(true);
    setFailure(null);
    try {
      await request();
    } catch (cause) {
      setFailure(cause);
    } finally {
      setWorking(false);
    }
  }

  const handlers: RowHandlers = {
    working,
    openMenuOf: preview?.openMenuOf ?? null,
    onLink: (name) =>
      run(async () => {
        const link = await actions.issueLink(name);
        setDialog({ kind: "link", link });
      }),
    onUnlock: (name) => run(() => actions.unlock(name)),
    onEnable: (name) => run(() => actions.enable(name)),
    onDisable: (name) => {
      setDialog({ kind: "disable", name });
    },
  };

  const failureText = failure === null ? null : describeFailure(failure);
  const shown = accounts?.filter((row) => showInactive || row.state !== "disabled") ?? null;
  return (
    <>
      <ScreenHeader
        title="운영자 계정"
        count={accounts === null ? undefined : count(accounts.length)}
        description="관리자 페이지에 로그인하는 계정을 만들고 막습니다. 시스템 관리자에게만 보입니다."
        action={
          <div className="flex shrink-0 items-center gap-2">
            <Button variant="secondary" onClick={onRefresh}>
              새로 고침
            </Button>
            {/* 링크를 만드는 요청이 가는 동안 막는다. 응답이 오면 링크 창이 열리므로 그 사이에 연 창을 덮어쓰지 않게 한다. */}
            <Button
              disabled={working}
              onClick={() => {
                setDialog({ kind: "create" });
              }}
            >
              계정 만들기
            </Button>
          </div>
        }
      />
      {notice}
      {failureText === null ? null : (
        <FailureAlert
          title="계정을 바꾸지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      <div className="flex">
        <Switch label="비활성 계정도 보기" checked={showInactive} onChange={setShowInactive} />
      </div>
      {shown === null ? (
        reading ? (
          <Progress value={null} label="계정을 읽는 중" />
        ) : null
      ) : shown.length === 0 ? (
        <p className="text-body text-text-muted">보일 계정이 없습니다.</p>
      ) : (
        <AccountTable rows={shown} now={now} currentName={currentName} handlers={handlers} />
      )}
      {dialog?.kind === "create" ? (
        <CreateAccountDialog
          onCreate={actions.create}
          onCreated={(link) => {
            setDialog({ kind: "link", link });
          }}
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
      {dialog?.kind === "link" ? (
        <PasswordLinkDialog
          link={dialog.link}
          addressOf={addressOf}
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
      {dialog?.kind === "disable" ? (
        <DisableAccountDialog
          name={dialog.name}
          tokenMinutes={tokenMinutes}
          onConfirm={() => actions.disable(dialog.name)}
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
    </>
  );
}

interface RowHandlers {
  /** 메뉴의 쓰기가 가는 중이다. 이 동안 다른 항목을 받지 않는다. */
  readonly working: boolean;
  /** 처음부터 메뉴를 연 줄의 이름. 견본만 준다. */
  readonly openMenuOf: string | null;
  readonly onLink: (name: string) => Promise<void>;
  readonly onUnlock: (name: string) => Promise<void>;
  readonly onEnable: (name: string) => Promise<void>;
  readonly onDisable: (name: string) => void;
}

interface TableProps {
  readonly rows: readonly AccountRow[];
  readonly now: Date;
  readonly currentName: string;
  readonly handlers: RowHandlers;
}

function AccountTable({ rows, now, currentName, handlers }: TableProps) {
  return (
    <ScrollRegion label="계정 표">
      <table aria-label="운영자 계정" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={HEAD}>
              계정 이름
            </th>
            <th scope="col" className={HEAD}>
              단계
            </th>
            <th scope="col" className={HEAD}>
              상태
            </th>
            <th scope="col" className={HEAD}>
              만든 시각
            </th>
            <th scope="col" className="h-row">
              <span className="sr-only">동작</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name} className="border-b border-border last:border-b-0">
              <td className={`h-row ${CELL}`}>
                <span className="font-mono text-mono">{row.name}</span>
                {row.name === currentName ? (
                  <span className="ml-2 text-small text-text-muted">지금 계정</span>
                ) : null}
              </td>
              <td className={`${CELL} whitespace-nowrap`}>{TIER_LABEL[row.tier]}</td>
              <td className={`${CELL} py-1`}>
                <Status row={row} now={now} />
              </td>
              <td className={`${CELL} whitespace-nowrap`}>
                <span className="font-mono text-mono text-text-muted">
                  {dateTime(row.created_at)}
                </span>
              </td>
              <td className="px-1 text-right">
                <RowMenu row={row} locked={isLocked(row, now)} handlers={handlers} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}

/** 상태 배지 하나와, 잠겼으면 그 옆에 잠김 배지와 풀리는 시각이다. */
function Status({ row, now }: { readonly row: AccountRow; readonly now: Date }) {
  const until = isLocked(row, now) ? row.locked_until : null;
  return (
    <span className="flex flex-wrap items-center gap-2">
      <AccountStatusBadge status={BADGE[row.state]} />
      {until === null ? null : (
        <>
          <AccountStatusBadge status="locked" />
          <span className="font-mono text-mono text-text-muted">{clock(until)}까지</span>
        </>
      )}
    </span>
  );
}

interface MenuItem {
  readonly label: string;
  readonly run: () => void;
  /** 이 항목 앞에 가르는 줄을 둔다. */
  readonly separated?: boolean;
}

/** 줄의 계정에 맞는 메뉴 항목들. 비어 있으면 메뉴가 없다. */
function itemsOf(
  row: AccountRow,
  { locked, handlers }: { readonly locked: boolean; readonly handlers: RowHandlers },
): MenuItem[] {
  const unlock: MenuItem = {
    label: "잠금 풀기",
    run: () => {
      void handlers.onUnlock(row.name);
    },
  };
  if (row.tier === "system_admin") {
    return locked ? [unlock] : [];
  }
  if (row.state === "disabled") {
    return [
      {
        label: "활성으로 바꾸기",
        run: () => {
          void handlers.onEnable(row.name);
        },
      },
    ];
  }
  return [
    {
      label: "비밀번호 링크 만들기",
      run: () => {
        void handlers.onLink(row.name);
      },
    },
    ...(locked ? [unlock] : []),
    {
      label: "비활성으로 바꾸기",
      separated: true,
      run: () => {
        handlers.onDisable(row.name);
      },
    },
  ];
}

/**
 * 열린 메뉴를 표 영역 위의 맨 위 층(popover)으로 올려 단추 바로 아래 오른쪽 끝에 맞춘다. 표를 감싼 영역(`ScrollRegion`)은 가로로
 * 밀리려고 `overflow` 를 가져서, 메뉴를 영역 안에 두면 마지막 줄 근처에서 영역 아래로 삐져나온 항목이 잘렸다. popover 는 조상의
 * `overflow` 에 잘리지 않고 문서의 DOM 자리(`rootRef` 의 후손)를 지켜서 메뉴 밖 누르기 판정은 그대로다. popover 를 모르는
 * 환경(jsdom)에서는 메뉴가 제자리에 그려지고, 스크롤하거나 창 크기가 바뀌면 단추에서 떨어지므로 닫는다.
 */
function usePopoverPlacement(menu: PopupMenu): void {
  const { open, triggerRef, menuRef, close } = menu;
  useLayoutEffect(() => {
    const element = menuRef.current;
    const trigger = triggerRef.current;
    if (!open || element === null || trigger === null || !("showPopover" in element)) {
      return;
    }
    const at = trigger.getBoundingClientRect();
    // 속성은 여기서 붙인다. JSX 에 두면 popover 를 모르는 환경에서도 속성만으로 메뉴가 숨는다.
    element.popover = "manual";
    element.showPopover();
    element.style.inset = "auto";
    element.style.top = `${String(at.bottom + 4)}px`;
    // 단추 아래에 메뉴가 들어갈 자리가 모자라고 위에는 있으면 단추 위로 올린다. 열려 있는 동안은 스크롤하면 닫히므로 스크롤로
    // 꺼낼 수 없다.
    const height = element.getBoundingClientRect().height;
    if (
      at.bottom + 4 + height > window.innerHeight - MENU_MARGIN &&
      at.top - 4 - height >= MENU_MARGIN
    ) {
      element.style.top = `${String(at.top - 4 - height)}px`;
    }
    // 좁은 폭에서 단추가 표 영역 안에서 화면 밖으로 밀려 있어도 메뉴는 화면 안에 머문다.
    const right = Math.max(MENU_MARGIN, document.documentElement.clientWidth - at.right);
    element.style.right = `${String(right)}px`;
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    return () => {
      if (element.matches(":popover-open")) {
        element.hidePopover();
      }
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [open, triggerRef, menuRef, close]);
}

/**
 * 줄 끝의 메뉴. 메뉴 단추 패턴이다(`hooks/usePopupMenu`). 항목이 없으면 단추도 없다. 쓰기가 가는 동안은 항목이 `aria-disabled`
 * 이고 눌러도 받지 않는다.
 */
function RowMenu({
  row,
  locked,
  handlers,
}: {
  readonly row: AccountRow;
  readonly locked: boolean;
  readonly handlers: RowHandlers;
}) {
  const menu = usePopupMenu({ initiallyOpen: handlers.openMenuOf === row.name });
  const menuId = useId();
  const items = itemsOf(row, { locked, handlers });
  usePopoverPlacement(menu);
  if (items.length === 0) {
    return null;
  }
  const label = `${row.name}의 동작`;
  return (
    <div ref={menu.rootRef} className="relative inline-block text-left">
      <IconButton
        ref={menu.triggerRef}
        icon="ellipsis"
        label={label}
        size="s"
        aria-haspopup="menu"
        aria-expanded={menu.open}
        aria-controls={menu.open ? menuId : undefined}
        onClick={menu.toggle}
      />
      {menu.open ? (
        <div
          ref={menu.menuRef}
          id={menuId}
          role="menu"
          aria-label={label}
          onKeyDown={menu.onMenuKeyDown}
          className="m-0 flex min-w-cell-min flex-col rounded-m border border-border bg-bg-raised p-1 shadow-float"
        >
          {items.map((item) => (
            <MenuEntry key={item.label} item={item} busy={handlers.working} choose={menu.choose} />
          ))}
        </div>
      ) : null}
    </div>
  );
}

function MenuEntry({
  item,
  busy,
  choose,
}: {
  readonly item: MenuItem;
  readonly busy: boolean;
  readonly choose: (action: () => void) => void;
}) {
  return (
    <>
      {item.separated === true ? (
        <div role="separator" className="my-1 border-t border-border" />
      ) : null}
      <button
        type="button"
        role="menuitem"
        tabIndex={-1}
        aria-disabled={busy}
        onClick={() => {
          if (!busy) {
            choose(item.run);
          }
        }}
        className={MENU_ITEM}
      >
        {item.label}
      </button>
    </>
  );
}
