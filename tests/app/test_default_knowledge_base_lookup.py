"""기본 지식베이스는 이름이 아니라 "기본" 표시로 찾는다(group-kb 명세 "이름과 식별자", 티켓 07).

운영자가 기본 지식베이스의 이름을 `default` 대신 "전사 공통"처럼 고칠 수 있으므로, 이름 `default`로
지식베이스를 찾는 코드는 이름을 고친 설치에서 기본 지식베이스를 못 찾는다. 평가 명령(`eval`)의
점검과 실행이 그랬다.
"""

import re
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "src" / "rag_engine"
BY_NAME = re.compile(r"""get_knowledge_base\(\s*(DEFAULT_NAME|["']default["'])\s*,?\s*\)""")


def test_이_저장소의_src는_기본_지식베이스를_이름_default로_찾지_않는다() -> None:
    files = sorted(SOURCE.rglob("*.py"))
    assert files, "훑을 파일이 없다"

    found = [
        str(path.relative_to(SOURCE))
        for path in files
        if BY_NAME.search(path.read_text(encoding="utf-8"))
    ]

    assert found == []


def test_이름으로_찾는_호출은_리터럴과_상수_둘_다_잡는다() -> None:
    assert BY_NAME.search("await catalog.get_knowledge_base(DEFAULT_NAME)")
    assert BY_NAME.search('await catalog.get_knowledge_base("default")')
    assert BY_NAME.search("await catalog.get_knowledge_base( 'default' )")
    assert BY_NAME.search("await catalog.get_knowledge_base(\n    DEFAULT_NAME,\n)")
    assert not BY_NAME.search("await catalog.get_knowledge_base(name)")
    assert not BY_NAME.search("await catalog.get_default_knowledge_base()")
