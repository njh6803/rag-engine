// 원천을 만들고 고치는 화면의 훅(admin 명세 "폴더 목록", "화면", 티켓 20). 폴더 목록은 눌러 내려갈 때마다 그 폴더의 `path` 로
// 한 번 읽고, 주기로 읽지 않는다(폴더 하나를 읽는 일이 공유 폴더에는 부담이고 운영자가 보고 있는 한 단계는 눌러야 바뀐다).
// 연결 확인은 눌렀을 때 한 번 보내고 결과를 그 자리에 남긴다.

import { useCallback, useEffect, useRef, useState } from "react";
import { type FolderList, readFolders, readGroups, type Group } from "../../../api/folders";
import { RequestFailure, unreachable } from "../../../api/failure";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/** 폴더 한 단계를 읽은 모양. 읽는 중이거나, 목록이 왔거나, 실패했다. */
export type FolderListState =
  | { readonly status: "loading" }
  | { readonly status: "ready"; readonly list: FolderList }
  | { readonly status: "failed"; readonly failure: RequestFailure };

export interface FolderBrowser {
  /** 지금 보는 폴더. 빈 글자는 원천 폴더(부모 폴더) 자신이다. */
  readonly path: string;
  readonly state: FolderListState;
  /** 그 경로의 목록을 읽는다. */
  readonly open: (path: string) => void;
  /** 같은 경로를 다시 읽는다(읽지 못했을 때 다시 하기). */
  readonly reload: () => void;
}

/**
 * 폴더를 눌러 내려가며 고르는 부품의 읽기. `forSource` 는 설정 화면에서 그 원천의 폴더를 쓰는 것으로 세지 않게 하는 원천 이름이다.
 * 경로를 바꾸면 앞 경로의 목록은 새 경로의 것으로 보이지 않고 새 경로를 읽는 중으로 돌아간다. 앞 읽기가 늦게 끝나도 지금 경로의
 * 목록을 덮지 않는다.
 */
export function useFolderBrowser(forSource: string | null): FolderBrowser {
  const [path, setPath] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<{
    readonly key: string;
    readonly state: FolderListState;
  } | null>(null);
  const key = JSON.stringify([path, forSource, attempt]);

  useEffect(() => {
    let current = true;
    readFolders(path, forSource).then(
      (list) => {
        if (current) {
          setSettled({ key, state: { status: "ready", list } });
        }
      },
      (error: unknown) => {
        if (current) {
          const failure = error instanceof RequestFailure ? error : unreachable(error);
          setSettled({ key, state: { status: "failed", failure } });
        }
      },
    );
    return () => {
      current = false;
    };
  }, [key, path, forSource]);

  const reload = useCallback(() => {
    setAttempt((count) => count + 1);
  }, []);
  return {
    path,
    state: settled?.key === key ? settled.state : { status: "loading" },
    open: setPath,
    reload,
  };
}

/** 그룹 이름 목록. 원천 만들기 창의 그룹 칸이 고른다. */
export function useGroups(): PolledRead<readonly Group[]> {
  return usePolledRead(["groups"], readGroups);
}

/** 연결 확인의 결과. 읽었거나 읽지 못했고, 확인한 때가 붙는다. */
export type CheckOutcome =
  | { readonly ok: true; readonly at: Date }
  | { readonly ok: false; readonly at: Date; readonly message: string };

export interface ConnectionCheckState {
  readonly pending: boolean;
  /** 마지막 확인의 결과. 확인한 적이 없거나 설정이 바뀌어 걷었으면 null 이다. 걷기 전에 보낸 확인의 늦은 결과는 쓰지 않는다. */
  readonly outcome: CheckOutcome | null;
  /** 확인 요청을 보낸다. 요청 함수가 읽었는지 아닌지를 돌려주고, 던지면(서버에 닿지 못함) 그 까닭을 결과로 적는다. */
  readonly run: (
    request: () => Promise<
      { readonly ok: true } | { readonly ok: false; readonly message: string }
    >,
  ) => Promise<void>;
  readonly clear: () => void;
}

export function useConnectionCheck(): ConnectionCheckState {
  const [pending, setPending] = useState(false);
  const [outcome, setOutcome] = useState<CheckOutcome | null>(null);
  // 요청마다 붙이는 번호. 확인하는 도중에 `clear()` 가 불리거나 새 확인이 시작되면 번호가 올라가고, 앞 요청이 늦게 끝나도 번호가
  // 달라 그 결과를 쓰지 않는다.
  const latest = useRef(0);
  const run = useCallback<ConnectionCheckState["run"]>(async (request) => {
    latest.current += 1;
    const mine = latest.current;
    setPending(true);
    setOutcome(null);
    try {
      const result = await request();
      if (latest.current === mine) {
        setOutcome({ ...result, at: new Date() });
      }
    } catch (error: unknown) {
      if (latest.current === mine) {
        const failure = error instanceof RequestFailure ? error : unreachable(error);
        setOutcome({ ok: false, at: new Date(), message: failure.message });
      }
    } finally {
      if (latest.current === mine) {
        setPending(false);
      }
    }
  }, []);
  const clear = useCallback(() => {
    latest.current += 1;
    setPending(false);
    setOutcome(null);
  }, []);
  return { pending, outcome, run, clear };
}
