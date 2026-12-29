# 22: DOCX의 덧말을 단 본래 글과 호환 대체 블록 안의 글이 빠지는 버그를 고친다

**What to build:** Word에서 덧말(글자 위에 작은 글로 음이나 뜻을 다는 것)을 단 낱말이 검색되고 조각에 실린다. 지금은 오류나 경고 없이 그 낱말이 통째로 빠진다. 새 기능을 모르는 프로그램을 위해 두 벌을 적어 두는 블록(`mc:AlternateContent`) 안의 글도 한 벌만 실린다.

**Blocked by:** 없음

**Status:** done

**앞 티켓:** core 19(`.scratch/core/issues/19-docx-wrapped-text.md`)의 셀프 리뷰가 찾았다(일지 `docs/journal/2026-12-27-1455-core-19-docx-wrapped-text.md`).

**본 것(손으로 봤다. 커밋한 프로브는 없다).** python-docx의 빈 문서에 XML 조각을 끼워 core 19의 파서로 읽었다. 문단 `앞 `, 덧말을 단 `韓`, ` 뒤`는 `앞  뒤`가 되었고, `mc:Choice`와 `mc:Fallback`에 글을 둔 `mc:AlternateContent`도 둘 다 나오지 않았다. Word가 저장한 파일이 아니다.

**까닭(코드를 읽었다. python-docx 1.2.0).** run의 글은 바로 아래의 `w:br`, `w:cr`, `w:noBreakHyphen`, `w:ptab`, `w:t`, `w:tab`만 잇는다(`docx/oxml/text/run.py`). 덧말의 본말은 `w:r/w:ruby/w:rubyBase/w:r` 안에 있다. `mc:AlternateContent`는 core 19의 벗기는 목록(`_WRAPPERS`)에 없다.

**정하는 것:**

- **덧말 자체(`w:rt`)를 실을지.** 본말(`w:rubyBase`)은 싣는다.
- **두 벌 가운데 무엇을 읽을지.** `mc:Choice`와 `mc:Fallback`을 둘 다 읽으면 같은 글이 두 번 실린다. 글상자는 core 19처럼 범위 밖이다.
- 위 XML 구조는 규격에 관해 알고 있는 것에 기댄 것이다. 구현할 때 규격 원문이나 Word가 저장한 파일로 먼저 확인한다.

- [x] 실패하는 시험을 먼저 쓴다(원칙 I).
- [x] 덧말을 단 낱말의 본말이 문서 차례대로 실린다.
- [x] `mc:AlternateContent` 안의 글은 한 번만 실린다.
- [x] 깨진 꼴을 넣어도 전에 읽히던 문서가 실패하지 않는다.
- [x] 검사 넷이 초록이다.

## Comments

- 2026-12-27: **덧말(`w:rt`)은 싣지 않는다.** 본말만 싣는다. 함께 실으면 글자마다 덧말을 단 문서에서 덧말이 본말 사이에 끼어 본말로 찾기 어려워진다. 그래서 덧말의 음(`韓`의 `한`)으로는 검색되지 않는다.
- 2026-12-27: **`mc:AlternateContent`는 `mc:Fallback`을 읽는다.** `Fallback`은 새 갈래의 확장을 모르는 읽기 프로그램 몫이고 이 파서는 확장을 모른다. `Fallback`이 없거나 비었으면 첫 `mc:Choice`를 읽는다. 이것은 규격의 읽기 규칙에서 나온 것이 아니라 글을 잃지 않으려고 일부러 벗어난 것이다.
- 2026-12-27: **규격 확인을 하지 못했다.** 규격 원문(ISO/IEC 29500-3은 403)과 Word가 저장한 파일 둘 다 보지 못했고 이 PC에 Word가 없다. Microsoft Learn의 Open XML SDK 페이지와 OpenOffice 위키를 가공본으로 읽었다(일지 `2026-12-27-2208-core-22-docx-ruby-alternate-content.md`).
