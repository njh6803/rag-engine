# artifact-publish-overwrites-newer-version: 아티팩트에 파일을 올릴 때 그사이 생긴 다른 버전을 모르고 덮었다

**상태:** 열림
**어디로:** `.claude/skills/ui-design/SKILL.md` 5(이어 올리기 직전에 아티팩트의 지금 버전을 읽어 이 세션이 마지막으로 올린 버전과 맞대고, 올린 결과의 `appliedOver`가 그 버전인지 본다는 문장을 더한다)
**승인:** 자체 승인 2026-12-23, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-23-1626-doc-permission-screens.md, 2026-12-24-0758-db-source-screens.md(2회차: db-source 화면 세션이 올리지 않은 버전이 두 번 생겼고, 두 번 다 `canvas.json`을 올린 뒤에야 알았다. 화면 파일은 그대로였고, `canvas.json`에서 덮은 것이 있는지는 확인하지 못했다), ADR 불필요

doc-permission 화면 세션이 `publish_files`를 `mode: "patch"`로 부르며 옛 버전을 `base_version`으로 넘겼는데, 도구는 거절하지 않고 새 버전 위에 덮었다. 최신이 아니면 거절한다고 적은 것은 `publish_version`의 설명이고 `publish_files`의 설명에는 그 말이 없다. 사람이 웹에서 화면을 고친 직후였다면 그 고침이 사라졌을 자리다. 도구는 옛 버전을 읽어 주지 않아 무엇을 덮었는지 뒤에 확인할 수도 없다.
