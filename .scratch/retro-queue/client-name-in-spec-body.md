# client-name-in-spec-body: 명세 본문에 특정 MCP 클라이언트(agent-os)의 이름과 그 가짜 서버의 계획을 적어 셀프 리뷰가 원칙 III로 잡았다

**상태:** 만료 2026-11-30
**어디로:** `tools/check_glossary_avoid.py`(대기열 glossary-avoid-check가 처방한 검사. 다섯 번째면 그 낱말 목록에 `agent-os`를 더해 `.scratch/*/spec.md`와 `docs/adr/`의 산문에서 경고한다. 코드 스팬과 `>` 인용 줄은 뺀다. 지침은 `docs/constitution/principles.md` 원칙 III가 이미 있다)
**승인:** 자체 승인 2026-11-11, 3회차(이미 있는 지침을 어긴 사건이라 회차를 센다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-11-11-1534-doc-permission-list-filter.md, 2026-11-14-2150-release-image-after-agent-os.md(3회차), ADR 불필요

core 명세의 `[사용자 선택]` 항목(전문 창)과 머리의 근거 줄에 agent-os의 base-agent 명세가 넘긴 물음이라는 출처와 agent-os의 가짜 검색 서버가 이 모양을 따른다는 계획을 적었다. 표준 축 Nit이 특정 클라이언트의 이름과 계획을 계약의 본문에 적은 것으로 잡았고, 반영에서 한 MCP 클라이언트 쪽이 정리한 것으로 바꾸고 계획 문장을 뺐다. 두 자리의 산문에 그 낱말은 지금 0건이라 거짓 양성이 없다(2026-11-12에 ADR 0016이 들어오며 `docs/adr/`의 산문에 생겼다. 그 ADR은 agent-os를 MCP 클라이언트가 아니라 하네스의 원천으로 들므로, 검사를 지을 때 이 쓰임을 어떻게 가를지 정한다. ADR 0016 Consequences "원칙 III"). 근거로 드는 문서의 이름(Claude Code 공식 문서)을 낱말 목록에 넣을지는 판정이 필요하다. PR #12의 claude-review가 그 면제는 원칙 III의 문구에서 나오지 않는다고 했고, 그 PR은 인용을 명세에서 일지로 옮겼다. 같은 모양의 검사라 glossary-avoid-check를 반영할 때 함께 묶는다.

1회차의 일지는 2026-11-11-0929-core-get-document-text-window.md다. 2회차는 doc-permission 계획을 고친 세션이다. 기능 계획 `.scratch/doc-permission/plan.md`의 본문에 클라이언트의 이름은 적지 않았지만 그 클라이언트의 동작과 요청자 전달 설계를 서술해 표준 축 Minor가 원칙 III로 잡았고, 반영에서 범용 사용 장면으로 고쳤다. 이름이 없는 꼴이라 위 낱말 목록 검사로는 잡히지 않는다. 3회차는 release-image 기능 계획에 agent-os의 첫 릴리스 뒤로 미룬 설계 인터뷰의 대기를 적은 세션이다. agent-os를 릴리스 규약의 원천으로 든 것은 ADR 0016의 쓰임이지만, 첫 초안이 그 저장소의 진행 상황(ADR, 명세, 열린 PR)과 "두 저장소의 판 번호 관계"(초안의 글자 그대로다. 그 저장소의 일지 원문은 그 저장소가 이 서버의 릴리스 번호를 고정하는 관계)를 기능 계획 본문에 함께 적어 셀프 리뷰 두 축이 원칙 III로 짚었다. 반영에서 둘을 뺐다. 기능 계획은 위 낱말 검사의 범위 밖이고, 하네스 원천으로서의 이름은 그 본문에 남는다.
