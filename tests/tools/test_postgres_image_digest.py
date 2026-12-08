"""데이터베이스 이미지의 digest가 단독 compose와 이미지를 짓는 파일에서 같다(backup-upgrade 티켓 01,
명세 "이미지와 단독 compose"와 "Testing Decisions"의 저장소 상태 시험).

서버와 작업자 이미지는 백업 도구를 이 데이터베이스 이미지에서 옮겨 온다. 도구의 버전이 서버의 버전과
다르면 `pg_dump`가 뜨기를 거절하므로(ADR 0028이 든 프로브 `pg-client-in-image`), 두 자리가 어긋나면
올린 뒤에 백업이 만들어지지 않는다.
"""

import re
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[2]
COMPOSE: Final = ROOT / "deploy" / "standalone" / "compose.yaml"
DOCKERFILE: Final = ROOT / "deploy" / "images" / "Dockerfile"

# compose의 postgres 서비스가 쓰는 이미지 한 줄.
_COMPOSE_IMAGE: Final = re.compile(
    r"^  postgres:\n(?:    #.*\n)*    image: (?P<image>\S+)$", re.MULTILINE
)
# Dockerfile의 인자 한 줄.
_DOCKERFILE_ARG: Final = re.compile(r"^ARG POSTGRES_IMAGE=(?P<image>\S+)$", re.MULTILINE)
_DIGEST: Final = re.compile(r"^pgvector/pgvector:\S+@sha256:[0-9a-f]{64}$")


def _image(pattern: re.Pattern[str], text: str) -> str | None:
    found = pattern.search(text)
    return found.group("image") if found else None


def image_problems(compose_text: str, dockerfile_text: str) -> list[str]:
    """두 자리의 데이터베이스 이미지가 digest까지 같은지 본다. 어긋난 곳을 글로 돌려준다."""
    compose_image = _image(_COMPOSE_IMAGE, compose_text)
    dockerfile_image = _image(_DOCKERFILE_ARG, dockerfile_text)
    problems: list[str] = []
    if compose_image is None:
        problems.append("compose.yaml에서 postgres 서비스의 이미지 줄을 찾지 못했다")
    elif _DIGEST.match(compose_image) is None:
        problems.append("compose.yaml의 postgres 이미지가 digest로 고정되어 있지 않다")
    if dockerfile_image is None:
        problems.append("Dockerfile에서 ARG POSTGRES_IMAGE 줄을 찾지 못했다")
    elif _DIGEST.match(dockerfile_image) is None:
        problems.append("Dockerfile의 POSTGRES_IMAGE가 digest로 고정되어 있지 않다")
    if compose_image and dockerfile_image and compose_image != dockerfile_image:
        problems.append(f"두 자리가 다르다: {compose_image} / {dockerfile_image}")
    return problems


def test_이_저장소의_compose와_Dockerfile은_같은_데이터베이스_이미지를_가리킨다() -> None:
    compose_text = COMPOSE.read_text(encoding="utf-8")
    dockerfile_text = DOCKERFILE.read_text(encoding="utf-8")

    assert image_problems(compose_text, dockerfile_text) == []
    # 훑은 범위가 비면 위반 0으로 조용히 초록이므로 두 자리를 실제로 찾았는지 따로 본다.
    assert _image(_COMPOSE_IMAGE, compose_text) is not None
    assert _image(_DOCKERFILE_ARG, dockerfile_text) is not None


def test_Dockerfile의_digest가_compose와_다르면_잡는다() -> None:
    compose_text = COMPOSE.read_text(encoding="utf-8")
    dockerfile_text = DOCKERFILE.read_text(encoding="utf-8")
    image = _image(_DOCKERFILE_ARG, dockerfile_text)
    assert image is not None
    digest = image.rsplit(":", 1)[1]
    broken = dockerfile_text.replace(digest, "0" * len(digest))

    problems = image_problems(compose_text, broken)

    assert len(problems) == 1
    assert "두 자리가 다르다" in problems[0]


def test_digest가_아닌_태그만_적으면_잡는다() -> None:
    compose_text = COMPOSE.read_text(encoding="utf-8")
    dockerfile_text = DOCKERFILE.read_text(encoding="utf-8")
    image = _image(_DOCKERFILE_ARG, dockerfile_text)
    assert image is not None
    tag_only = image.split("@", 1)[0]

    problems = image_problems(compose_text, dockerfile_text.replace(image, tag_only))

    assert any("digest로 고정되어 있지 않다" in problem for problem in problems)


def test_줄을_찾지_못하면_잡는다() -> None:
    assert image_problems("", "") == [
        "compose.yaml에서 postgres 서비스의 이미지 줄을 찾지 못했다",
        "Dockerfile에서 ARG POSTGRES_IMAGE 줄을 찾지 못했다",
    ]
