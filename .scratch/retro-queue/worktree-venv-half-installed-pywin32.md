# worktree-venv-half-installed-pywin32: 새 워크트리의 `.venv`에 `pywin32`가 반쪽만 깔려 `uv sync`가 초록인데 `pytest`가 `pywintypes`를 못 불러온다

**상태:** 만료 2026-12-16
**어디로:** `CLAUDE.md`(환경 함정 절에 한 줄: 새 워크트리에서 `import pywintypes`가 실패하면 `uv sync --reinstall-package pywin32`. 더하는 문장이라 다섯 번째에 반영한다. 도구로 잡으려면 워크트리 진입 훅이나 `tools/`의 점검이 닿는 자리다)
**승인:** 자체 승인 2026-12-01, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-01-2344-admin-sync-cancel-and-progress.md, ADR 불필요

admin 07 세션의 워크트리에서 `uv run pytest`가 `conftest.py`를 읽다가 `ModuleNotFoundError: No module named 'pywintypes'`로 멈췄다. `uv sync`는 종료 코드 0이었고 `uv pip list`에도 `pywin32 312`가 있었으나, `.venv/Lib/site-packages`에는 `pywin32-312.dist-info`와 `pywin32-312.data`만 있고 `win32/`, `pywin32.pth`, `pywin32_system32`가 없었다(주 체크아웃에는 모두 있다). `uv sync --reinstall-package pywin32`가 고쳤다. 잃은 것은 원인을 찾는 시간이고 데이터는 아니다.
