# change-log 화면

감사 기록(누가 언제 무엇을 바꿨는지, 어떤 요청이 권한이 없어 거부됐는지, 누가 어떤 파일을 가져갔는지 한 줄씩 남긴 것)을 시스템 관리자가 보고 거르고 내보내는 화면과, 같은 화면의 로그인 기록 탭이다. 원천, 그룹, 문서, 계정 화면에서 그 대상의 기록으로 가는 링크도 든다. 시작 프롬프트 [screens-prompt.md](screens-prompt.md)로 Design 아티팩트(https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY)에 그렸다. 사람이 2026-12-27에 자세한 내용이 열리는 자리는 "누른 줄 바로 아래"(1a)를, 목록 한 줄은 "칸으로 나눈 표"(2a)를, 거르는 칸은 "목록 칸과 켜고 끄는 스위치"(3a)를, 긴 글의 이전 값과 새 값은 "하나로 합쳐 바뀐 줄 표시"(4c)를 골랐고, 정해진 화면 5장과 고른 안으로 그린 화면 9장을 확정했다. 쪽 3의 아홉 화면은 한 번 확정한 뒤 글을 고쳐 같은 날 다시 확정했다. 고르고 옮긴 차례는 `/ui-design`이 원천이고, 표의 칸은 `docs/agents/issue-tracker.md` 화면 디자인 절이 원천이다.

- 옮긴 것은 화면 14장(쪽 2의 5, 쪽 3의 9), 화면이 불러 쓰는 부품 16개, `canvas.json`이다. 표의 화면 번호는 시작 프롬프트의 번호다.
- `canvas.json`은 옮기지 않은 보드 13개도 가리킨다. 견주려고 그린 안 12개(`detail-a`, `detail-b`, `detail-c`, `list-a`, `list-b`, `list-c`, `filter-a`, `filter-b`, `filter-c`, `long-a`, `long-b`, `long-c`)와 그 안에서만 쓰는 부품 1개(`cmp-audit-table`)다. 고른 안 넷도 견주는 보드로는 옮기지 않았고, 완성 화면인 7과 8에 들어 있다. 이 보드들은 아티팩트에서 본다.
- 기준 커밋 `aac3d5d`는 그릴 때 읽은 근거 문서의 커밋이다. 디자인 시스템 버전 `1797956376-2953`은 2026-12-24에 읽은 버전이다.
- 화면 파일은 형식이 내주는 `./support.js`와 옮기지 않은 `ds/agent-os/`를 불러온다. 그래서 저장소의 사본만으로는 그려지지 않는다. 그림은 아티팩트 링크로 본다.
- 이 세션은 브라우저에 띄워 재지 않았다. 보드의 높이는 어림한 값이라 아래가 비거나 잘린 보드가 있을 수 있다. 소스는 스크립트로 점검했다(불러 쓰는 부품이 모두 있는지, 본문이 부르는 값이 있는지, 필요한 글꼴이 올라가 있는지, 거른 때마다 목록의 줄 수가 맞는지).
- 옮긴 31개는 다시 확정한 뒤의 아티팩트 버전 `1798356868-c254`에서 모두 다시 받은 것이다. sha256이 받은 결과 머리의 값과 모두 같다(스크립트로 견줬다). CR이 든 파일은 없다.
- 화면에 든 이름, 시각, 접속 주소, 건수, 번호, SQL 문은 지어낸 예시다.
- **사람이 따로 고른 것.** 계정 화면의 줄 메뉴에는 "이 계정이 한 일 보기"(누가 칸을 거른다)와 "이 계정에 한 일 보기"(대상 칸을 거른다)를 둘 다 둔다. ADR 0045는 대상으로 거른 목록만 정했다.
- **그리면서 새로 정한 것.** 시작 프롬프트에 없었고 화면과 함께 확정했다. 명세가 다시 정할 수 있다.
  - 로그인 기록에 적는 일 열네 가지의 이름. 로그인 성공, 로그인 실패, 계정 잠김, 잠금 풀기, 로그아웃, 로그인 도용 의심, 계정 생성, 비활성으로 바꾸기, 활성으로 바꾸기, 비밀번호 링크 생성, 비밀번호 정하기, 비밀번호 바꾸기, 시스템 관리자 정하기, 서명 키 바꾸기다. "로그인 도용 의심"은 이 세션이 지은 이름이다. 이미 바꾼 로그인 번호가 10초가 지나 다시 와서 서버가 그 로그인을 끊은 일이다(`src/rag_engine/app/login.py`의 `REFRESH_REUSED`). 이 이름은 확정을 묻는 글에서 알렸다. "시스템 관리자 정하기"는 관리 명령으로 시스템 관리자의 비밀번호만 다시 정한 때에도 남는다(`src/rag_engine/app/system_admin.py`).
  - 로그인 기록의 "한 쪽" 칸은 자기 로그인이거나 누가 했는지 모르는 일(로그인 실패, 계정 잠김, 로그인 도용 의심)이면 비워 둔다. 계정이 비어 있는 줄은 둘로 갈라, 서명 키 바꾸기에는 "해당 없음", 없는 이름으로 온 로그인 실패에는 "없는 계정"이라고 적는다. 로그인 기록의 줄은 펼치지 않는다.
  - 대상 화면의 링크로 들어오면 대상 칸이 적는 칸에서 X가 붙은 표시("원천 gw-notice")로 바뀐다.
  - 계정 화면에서 시스템 관리자의 줄에는 지금 계정이 잠겼을 때만 메뉴가 있고 "잠금 풀기" 하나가 든다(`web/apps/admin/components/organisms/AccountList.tsx`의 `itemsOf`). 잠기지 않았을 때도 메뉴를 두고 감사 기록으로 가는 둘을 넣는다. 그림은 잠기지 않은 때이고, 잠겼을 때의 "잠금 풀기"를 빼려는 것이 아니다. 두 글의 끝에는 프롬프트에 없던 "보기"를 붙였다.
- **프롬프트에 없이 그림에 든 글.** 화면과 함께 확정했다.
  - 빈 목록의 "조건에 맞는 기록이 없습니다", "기간을 넓히거나 다른 조건을 지워 보세요. 3년이 지난 기록은 서버가 삭제합니다.", "조건 모두 지우기".
  - 내보내기 창의 "지금 목록에 거른 조건 그대로 파일 하나로 받습니다."와 형식마다의 설명 둘, "파일에는 계정 이름, 접속 주소, 문서 제목, 볼 수 있는 대상에 적은 식별자, SQL 문이 들어 있을 수 있습니다. 내보낸 일은 감사 기록에 한 줄 남습니다."
  - 자세한 내용 아래의 설명. SQL 미리 보기, 문서 삭제, 거부된 요청, 비밀번호 정하기, 비밀번호 링크 생성, 백업 복원, 지금 동기화의 줄에 하나씩 있다. 비밀번호의 이전 값과 새 값 자리에는 "값을 남기지 않습니다", "바꿨습니다. 값은 남기지 않습니다", "정했습니다. 값은 남기지 않습니다"를 적었다.
  - 긴 글 위의 "− 는 빠진 줄, + 는 더해진 줄입니다. 나머지는 그대로입니다."와 복사 단추 둘.
  - 대상 칸의 자리 글. 넓은 화면은 "이름이나 문서 키로 찾기"이고, 칸의 이름이 보이지 않는 375에서는 "대상의 이름이나 문서 키로 찾기"다.
  - 로그인 기록의 줄 아래 설명 셋. "비밀번호를 잇달아 틀려 계정을 잠갔습니다.", "이미 쓴 로그인 번호가 다시 와서 그 로그인을 끊었습니다.", "없는 계정 이름으로 로그인하려 했습니다. 적은 이름은 남기지 않습니다."
  - 거부 화면의 "감사 기록은 시스템 관리자만 봅니다. 누가 무엇을 바꿨는지 확인해야 하면 시스템 관리자에게 알리세요."
  - 로그인 기록 탭의 설명 "누가 언제 어디서 로그인했는지와 실패한 로그인, 계정에 일어난 일을 3년 동안 남깁니다. 시스템 관리자에게만 보입니다."
- **확정을 거두고 고친 것.** 옮긴 뒤에 글을 ADR과 용어집과 코드에 대 보고, 이어서 커밋 전 셀프 리뷰에서 찾았다. 쪽 3 아홉 화면의 확정을 거두고 고쳤고, 사람이 2026-12-27에 고친 글을 글자 그대로 적은 질문에 다시 확정했다.
  - 동작의 말. ADR 0029의 "동작의 말"(생성, 수정, 삭제)에 맞춰 "문서 지우기"를 "문서 삭제"로, "원천 만들기"를 "원천 생성"으로, "계정 만들기"를 "계정 생성"으로, "비밀번호 링크 만들기"를 "비밀번호 링크 생성"으로, 빈 목록의 "서버가 지웁니다"를 "서버가 삭제합니다"로 바꿨다. 시작 프롬프트에는 옛 말("문서 지우기")이 남아 있다. "조건 모두 지우기"는 삭제가 아니라 거르는 조건을 푸는 일이라 그대로 두었다.
  - 문서 삭제의 설명. "문서의 제목과 키만 남기고 내용은 남기지 않습니다."는 같은 줄에 원천과 문서 번호와 인증 토큰 번호도 남으므로 틀린 말이다. "이 기록에 문서의 내용은 남기지 않습니다."로 바꿨다. "이 기록에"를 붙인 것은 삭제한 문서를 되돌릴 수 없다는 뜻으로 읽히지 않게 하려는 것이다.
  - 계정 잠김의 설명. "비밀번호를 다섯 번 틀렸습니다."를 "비밀번호를 잇달아 틀려 계정을 잠갔습니다."로 바꿨다. 잠금이 풀린 뒤 또 틀리면 여섯 번째에도 잠기고, 네 번 틀린 뒤 다섯 번째에 맞혀도 잠김 줄이 남는다(`src/rag_engine/domain/operators.py`의 `lock_duration`, `src/rag_engine/app/login.py`의 독스트링).
  - SQL 미리 보기의 대상. "원천 gw-notice"를 "연결 groupware"로 바꿨다. 미리 보기 요청은 연결의 이름과 설정만 받아 서버가 어느 원천인지 모르고, 저장하기 전이면 원천이 없다(`.scratch/db-source/spec.md`의 "미리 보기"). 그래서 원천 화면에서 들어온 목록(9a)에는 미리 보기 줄이 없다.
  - 비밀번호 정하기의 설명. 계정을 만들 때 난 첫 링크에는 "비밀번호 링크 생성" 줄이 따로 없을 수 있어 "'비밀번호 링크 생성' 줄이나 '계정 생성' 줄"로 바꿨다.
  - 지금 동기화의 설명. 동기화 기록은 90일 뒤에 삭제되므로 "90일 동안 볼 수 있습니다"로 바꿨다.
  - 거부의 설명. 인증 토큰의 거부에도 맞도록 "이 계정에"를 뺐다.
  - 내보내기 창의 안내. ADR 0045가 내보낸 파일에 남는다고 적은 문서 제목과 식별자를 더했다.
  - 예시 줄. 09:30에 내보낸 줄의 수, 로그인 없이 일한 계정의 로그인 줄, 원천 상세(5a)의 동기화 기록과 시각이 어긋난 "지금 동기화"와 "원천 생성" 줄, 감사 기록에는 없던 서명 키 바꾸기의 시각을 서로 맞췄다. 없는 이름으로 온 로그인 실패 줄을 하나 더했다.
- **앞 기능의 화면에서 바꾼 것.**
  - 원천 상세(5a)는 doc-permission의 `src-refused`에서 받지 않은 문서의 알림을 빼고 예시 원천을 `gw-notice`로 바꾼 뒤 링크를 더했다. 동기화 기록의 줄도 예시에 맞춰 새로 적었다.
  - 그룹 상세(5b)는 doc-permission의 `group`에, 문서 화면(5c)은 hwp-binary의 `doc-view-table`에 링크를 더했다. 이 폴더에 없는 목록 화면으로 가던 링크는 `#`으로 돌렸다.
  - 계정 화면(5d)은 admin의 `fx-accounts`에서 줄 메뉴에 둘을 더하고, 시스템 관리자의 줄에 메뉴를 두고, `lee.qa`의 상태를 '활성'으로 바꿨다. 메뉴가 열린 줄은 `park.sre`다.
  - 거부 화면(6)은 diag-bundle의 `sys-denied`에서 제목과 글을 바꿨다.
  - 왼쪽 메뉴와 위 막대에는 '계정'과 '시스템' 사이에 '감사 기록'을, 상태 배지에는 '거부됨'을 더했다.
- **그림이라 실제와 다른 것.**
  - 거르는 칸(감사 기록의 기간, 누가, 한 일, 대상과 로그인 기록의 기간, 계정, 일어난 일)을 바꿔도 목록은 그대로다. "사람이 한 일만 보기" 스위치, 대상 표시의 X, "조건 모두 지우기"만 목록과 건수를 바꾼다. 쪽 넘기기, 내보내기와 복사 단추, 대상 화면의 링크도 움직이지 않는다.
  - 빈 목록(9b)에서 "조건 모두 지우기"를 누르면 목록과 건수만 처음으로 돌아가고, 손으로 켠 스위치와 바꾼 칸은 그대로 남는다. 짓는 화면에서는 거르는 칸 모두와 스위치가 처음 값으로 돌아가야 한다.
  - 계정 화면(5d)의 열린 메뉴는 위쪽이 표의 틀에 가려진다. 항목은 다섯인데(비밀번호 링크 만들기, 잠금 풀기, 이 계정이 한 일 보기, 이 계정에 한 일 보기, 비활성으로 바꾸기) 위의 둘이 가려지고, 이 기능이 더한 둘은 보인다. 토큰 값으로 셈하면 메뉴는 188px이고 위로 열릴 자리는 약 115px이다. 제품의 메뉴는 표 밖에 떠서 가려지지 않는다(`web/apps/admin/components/organisms/AccountList.tsx`의 `usePopoverPlacement`).
  - 목록은 318건이라고 적었지만 예시 줄은 열둘이다. 로그인 기록도 142건에 줄이 스물이다.
  - 화면마다 본 때가 다르다. 감사 기록과 로그인 기록은 2026-12-24 14:22 뒤, 원천 상세(5a)는 15:00 뒤이면서 다음 실행인 16:00 전, 계정 화면(5d)은 `park.sre`의 잠금이 풀리는 15:42 전이다. 그래서 그 잠김은 로그인 기록의 예시에 없다.
  - 375의 목록(12a)은 성공한 줄에 결과를 적지 않고 거부된 줄에만 배지를 단다. 링크로 들어온 대상 표시도 375에서는 그리지 않았다.
  - 내보내기 창은 감사 기록 탭의 것만 그렸다. 로그인 기록 탭의 글은 `cmp-audit-export`의 속성 `tab`이 `login`일 때 나온다.
  - "원천 생성" 줄의 자세한 내용에는 연결, 일정, 그룹만 있고 SQL 문이 없다. SQL 문도 저장한 설정이라 실제로는 적는다(ADR 0045).
  - 원천 상세(5a)의 동기화 기록은 처음 만든 때의 일정(매일)과 바꾼 뒤의 일정(매시간)이 섞인 예시다.
- **한 화면 안에 두 말이 함께 있다.** 계정 화면의 단추와 메뉴는 "계정 만들기", "비밀번호 링크 만들기"이고(admin이 지은 글 그대로다), 감사 기록과 로그인 기록은 같은 일을 "계정 생성", "비밀번호 링크 생성"으로 적는다. 원천 상세(5a)의 메뉴도 옛 말 "지우기"를 그대로 쓴다. admin의 옛 말을 맞추는 일은 따로 한다(ADR 0029 "동작의 말", `.scratch/backup-upgrade/design/README.md`의 "admin 화면에 남은 말").
- **명세가 정할 것.** 그리면서 드러났고 그림이 답하지 않는다. ADR 0045의 "명세에 넘기는 것"에 더해 본다.
  - 한 일을 묶은 일곱 갈래(설정을 바꾼 일, 권한을 바꾼 일, 문서에 한 일, 단추로 시킨 일, 가져간 파일, SQL 미리 보기, 거부된 요청)와 일마다의 이름, 어느 일이 어느 갈래인지. 거부된 요청은 결과라서 다른 갈래와 겹칠 수 있다.
  - 처음 기간을 지난 30일로 둘지. "날짜 고르기"를 누른 뒤의 모양은 그리지 않았다.
  - "사람이 한 일만 보기"가 빼는 것. 그림은 인증 토큰으로 온 줄만 빼고 서버 명령과 비밀번호 링크의 줄은 남긴다. 처음 값은 꺼짐이다.
  - 보관 기간을 3년이 아니게 둔 설치에서 "3년"이라고 적은 글 넷(두 탭의 설명, 빈 목록의 글, 기간 칸의 "보관하는 3년 모두").
  - 동기화 기록의 보관 일수를 바꾼 설치에서 지금 동기화의 설명에 적은 "90일". 원천을 완전히 지우면 동기화 기록도 함께 사라진다(`src/rag_engine/app/cleanup.py`).
  - 원천 화면에서 SQL 미리 보기를 실행했을 때 그 원천도 줄에 적을지. 적으려면 미리 보기 요청이 원천의 번호를 함께 보내야 한다. 원천으로 거른 목록에 그 원천의 문서에 한 일이 드는지도 함께 정한다.
  - 이름이 같은 인증 토큰 둘을 목록에서 가르는 방법. ADR 0045의 수락 장면은 누가 자리에 이름과 번호가 적힌다고 하는데, 그림은 목록과 '누가' 칸에 이름만, 자세한 내용에 번호를 적는다.
  - 대상 칸에 적은 글을 무엇과 어떻게 맞춰 보는지. 이름과 문서 키가 그때의 값으로 남으므로 이름이 바뀐 대상은 옛 이름과 새 이름의 줄이 갈린다. 링크는 번호로 거르고(ADR 0045), 운영자 계정은 이름으로 거른다.
  - 만든 일과 삭제한 일의 줄이 무엇을 보일지. 그림의 "원천 생성"은 이전 값을 "없음"으로 적었고, 원천이나 그룹을 삭제한 줄은 그리지 않았다.
  - 링크로 들어온 대상 표시의 이름. 번호로 거르므로, 이름이 바뀌었거나 그 대상의 줄이 하나도 없을 때 무슨 이름을 보일지.
  - 건 조건이 없는데 목록이 빈 때(이 기능을 올린 직후)의 글. 그림의 빈 목록은 조건을 지우라고 한다. 스위치를 켠 채 '누가'에서 인증 토큰을 고르면 늘 비는 것도 함께 정한다.
  - 새 줄이 쌓이는 동안 쪽을 넘길 때 줄이 겹치거나 빠지지 않게 하는 방법과, 내보내기 창의 건수, 내보낸 줄에 적는 수, 파일의 실제 줄 수가 갈리는 때.
  - 줄을 펼친 채 거르거나 쪽을 넘긴 때와, 자세한 내용 하나를 가리키는 주소를 둘지. 고른 안(1a)에는 줄마다의 주소가 없다.
  - 불러오는 중의 화면, 불러오지 못한 때의 화면, 내보내는 중과 내보내기에 실패한 때의 창.
  - 접속 주소가 긴 때(IPv6)의 칸 폭. 그림의 칸은 118px이고 IPv4만 그렸다.
  - 대상이 이미 삭제된 줄에서 그 대상의 화면으로 가는 링크를 둘지. 그림의 목록에는 대상 화면으로 가는 링크가 없다.
  - 볼 수 없는 계정이 주소로 연 때 거부 줄을 남길지. 본뜬 백업 화면은 서버에 묻지 않고 안내만 보인다(`web/apps/admin/components/pages/BackupsPage.tsx`). 그대로 지으면 주소로 여는 것만으로는 거부 줄이 생기지 않아, ADR 0045의 수락 장면(백업 목록을 열려고 한 일이 거부되고 줄이 생긴다)과 갈린다.
  - 복원으로 사라진 기간을 로그인 기록 탭에서도 알릴지. 그림은 감사 기록의 복원 줄에만 적었고, 감사 기록도 다른 대상으로 거르면 그 줄이 보이지 않는다.
  - 백업 복원 줄의 설명을 어떻게 만들지. 그림은 백업한 때부터 복원한 때까지의 기록이 이 목록에 없다고 적었다. 복원하기 전에 파일을 남기지 못했거나 원본 파일을 되돌리는 단계가 실패한 때의 글은 없다.
  - 용도마다 SQL 문을 따로 적은 원천의 미리 보기 줄. 그림은 SQL 문이 하나인 때만 그렸다.

| 화면 | 화면 파일 | 근거 문서 | 기준 커밋 | 디자인 시스템 버전 | 아티팩트 | 비고 |
|---|---|---|---|---|---|---|
| 부품: 목록, 넓은 폭 | [cmp-audit-list.dc.html](cmp-audit-list.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 고른 안 1a와 2a다. 예시 줄이 여기 있다. |
| 부품: 목록, 375 | [cmp-audit-list-m.dc.html](cmp-audit-list-m.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 예시 줄이 `cmp-audit-list`와 같아야 하므로 고칠 때 함께 고친다. |
| 부품: 자세한 내용 | [cmp-audit-detail.dc.html](cmp-audit-detail.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 줄의 종류마다의 내용이 모두 여기 있고, 두 목록이 불러 쓴다. |
| 부품: 긴 글의 이전 값과 새 값 | [cmp-longtext.dc.html](cmp-longtext.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 고른 안 4c는 `variant`가 `merged`일 때다. 나머지 둘은 옮기지 않은 4a와 4b가 쓴다. |
| 부품: 거르는 칸 | [cmp-audit-filter.dc.html](cmp-audit-filter.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 고른 안 3a다. |
| 부품: 화면 머리와 탭 | [cmp-audit-head.dc.html](cmp-audit-head.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 두 탭이 함께 쓴다. |
| 부품: 내보내기 창 | [cmp-audit-export.dc.html](cmp-audit-export.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 로그인 기록 탭의 글은 `tab`이 `login`일 때다. |
| 부품: 감사 기록 보기 링크 | [cmp-audit-link.dc.html](cmp-audit-link.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. 새로 그렸다. 원천, 그룹, 문서 화면이 함께 쓴다. |
| 부품: 왼쪽 메뉴 | [cmp-nav.dc.html](cmp-nav.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품에 '감사 기록' 항목을 더했다. |
| 부품: 위 막대 | [cmp-topbar.dc.html](cmp-topbar.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품에 '감사 기록' 항목을 더했다. |
| 부품: 상태 배지 | [cmp-badge.dc.html](cmp-badge.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품에 '거부됨'을 더했다. |
| 부품: 계정 자리 | [cmp-account.dc.html](cmp-account.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품 그대로다. |
| 부품: 공개 범위 표시 | [cmp-scope.dc.html](cmp-scope.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품 그대로다. |
| 부품: UUID 복사 | [cmp-uuid.dc.html](cmp-uuid.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품 그대로다. |
| 부품: 볼 수 있는 대상 칸 | [cmp-target.dc.html](cmp-target.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. doc-permission의 부품 그대로다. 그룹 상세(5b)만 쓴다. |
| 부품: 적어서 추가하는 칸 | [cmp-tags.dc.html](cmp-tags.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 부품. 다른 화면이 `dc-import`로 불러 쓰고, 웹 편집 확인에 걸리게 줄을 둔다. hwp-binary의 부품 그대로다. `cmp-target`이 쓴다. |
| 5a. 원천 상세의 링크, 1280 | [src-audit.dc.html](src-audit.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 한 안으로 그려 확정했다. doc-permission의 화면을 바탕으로 했다. |
| 5b. 그룹 상세의 링크, 1280 | [grp-audit.dc.html](grp-audit.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 한 안으로 그려 확정했다. doc-permission의 화면을 바탕으로 했다. |
| 5c. 문서 화면의 링크, 1280 | [doc-audit.dc.html](doc-audit.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 한 안으로 그려 확정했다. hwp-binary의 화면을 바탕으로 했다. |
| 5d. 계정 화면의 줄 메뉴, 1280 | [acc-audit.dc.html](acc-audit.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 한 안으로 그려 확정했다. 메뉴의 둘을 함께 둘지는 따로 물었다. admin의 화면을 바탕으로 했다. |
| 6. 볼 수 없는 계정으로 연 화면, 1280 | [audit-denied.dc.html](audit-denied.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 한 안으로 그려 확정했다. diag-bundle의 화면을 바탕으로 했다. |
| 1·2·3·4·7. 감사 기록, 1280 | [audit.dc.html](audit.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 세 안씩 그려 1a, 2a, 3a, 4c를 골랐다. 글을 고쳐 다시 확정했다. |
| 8. 줄의 종류마다의 자세한 내용, 1280 | [audit-kinds.dc.html](audit-kinds.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 7의 화면을 줄 여덟을 펼친 채로 불러 쓴다. 글을 고쳐 다시 확정했다. |
| 9a. 원천 화면에서 들어온 목록, 1280 | [audit-source.dc.html](audit-source.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 7의 화면을 대상을 거른 채로 불러 쓴다. 글을 고쳐 다시 확정했다. |
| 9b. 조건에 맞는 기록 없음, 1280 | [audit-empty.dc.html](audit-empty.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 7의 화면을 빈 목록으로 불러 쓴다. 글을 고쳐 다시 확정했다. |
| 10. 로그인 기록, 1280 | [login.dc.html](login.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 글을 고쳐 다시 확정했다. |
| 11. 내보내기 창, 1280 | [audit-export.dc.html](audit-export.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 7의 화면 위에 창을 띄웠다. 글을 고쳐 다시 확정했다. |
| 12a. 감사 기록, 375 | [audit-m.dc.html](audit-m.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 한 줄을 세 줄로 적는다. 글을 고쳐 다시 확정했다. |
| 12b. 자세한 내용, 375 | [audit-detail-m.dc.html](audit-detail-m.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 12a의 화면을 줄 둘을 펼친 채로 불러 쓴다. 글을 고쳐 다시 확정했다. |
| 12c. 로그인 기록, 375 | [login-m.dc.html](login-m.dc.html) | `docs/adr/0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md`<br>`.scratch/change-log/plan.md`<br>`.scratch/change-log/design/screens-prompt.md` | `aac3d5d` | `1797956376-2953` | https://claude.ai/artifact/WZRbnzdQ7Te6Pd7P9o3yrY | 글을 고쳐 다시 확정했다. |
