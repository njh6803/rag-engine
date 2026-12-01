"use client";

// 로그인 화면(`/login`). 로그인 없이 열리는 화면이라 `AdminScreen` 을 지나지 않고, 글꼴 CSS 를 여기서 직접 싣는다.
//
// 뜰 때 두 가지를 읽는다. 첫 계정 확인(`GET /api/v1/auth/setup`)이 참이면 입력 칸 대신 첫 계정을 만드는 명령을 보인다.
// 지금 누구인지(`GET /api/v1/auth/me`)가 읽히면 이미 로그인한 것이라 `next` 나 `/` 로 보낸다(명세 "화면").
//
// `next` 는 같은 출처의 주소일 때만 받는다(`api/session` 의 `nextTarget`). 받지 못하면 `/` 다. 이 화면의 주소(로그인과 비밀번호
// 정하기)도 받지 않는다.
// 두 읽기가 끝나기 전에는 입력 칸을 세우지 않는다. 칸이 섰다가 명령 안내로 바뀌거나, 이미 로그인한 사람에게 칸이 잠깐 보이는
// 일을 막는다. 브라우저가 이 주소를 안전한 자리(https 나 localhost)로 보지 않으면(`window.isSecureContext`가 거짓) 쿠키를
// 받아 주지 않으므로 로그인 단추를 막고 까닭을 알린다.

import "@rag-engine/ui/fonts.css";
import { useEffect } from "react";
import { goTo, nextTarget, noticeOf } from "../../api/session";
import { useLogIn, useNeedsFirstAccount, useSignedIn } from "../../hooks/queries/session";
import { useCurrentUrl } from "../../hooks/useCurrentUrl";
import { FirstAccountGuide } from "../organisms/FirstAccountGuide";
import { LoginForm } from "../organisms/LoginForm";
import { EntryFrame } from "../templates/EntryFrame";

function LoginScreen({ url }: { readonly url: URL }) {
  const notice = noticeOf(url.searchParams.get("notice"));
  const destination =
    nextTarget(url.searchParams.get("next"), url.origin) ?? new URL("/", url.origin).href;
  const signedIn = useSignedIn();
  const setup = useNeedsFirstAccount();
  const attempt = useLogIn(destination);
  const leaving = signedIn.data !== undefined;

  useEffect(() => {
    if (leaving) {
      goTo(destination);
    }
  }, [leaving, destination]);

  const asked =
    (signedIn.data !== undefined || signedIn.error !== undefined) &&
    (setup.data !== undefined || setup.error !== undefined);
  if (!asked || leaving) {
    return <EntryFrame>{null}</EntryFrame>;
  }
  return (
    <EntryFrame>
      {setup.data === true ? (
        <FirstAccountGuide />
      ) : (
        <LoginForm
          notice={notice}
          insecure={!window.isSecureContext}
          state={attempt}
          onSubmit={attempt.submit}
        />
      )}
    </EntryFrame>
  );
}

export function LoginPage() {
  const url = useCurrentUrl();
  if (url === null) {
    return <EntryFrame>{null}</EntryFrame>;
  }
  return <LoginScreen url={url} />;
}
