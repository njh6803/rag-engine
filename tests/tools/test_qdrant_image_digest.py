"""Qdrant 이미지의 digest가 시험, 평가, CI, 단독 compose에서 같다(qdrant-search 티켓 07).

어느 하나만 올리면 시험이 본 Qdrant와 설치가 띄우는 Qdrant가 달라진다. 데이터베이스 이미지의 선례는
`test_postgres_image_digest.py`다.

못 보는 것. `qdrant/qdrant`로 시작하는 `image:` 줄만 읽는다. 다른 이름으로 받는 거울 레지스트리의
이미지나 셸 명령의 `docker run`은 보지 않는다.
"""

import re
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[2]
# 파일마다 있어야 하는 Qdrant 이미지 줄의 수. CI는 `python`과 `e2e` 잡이 하나씩이다.
PLACES: Final = {
    "compose.test.yml": 1,
    "compose.eval.yml": 1,
    ".github/workflows/ci.yml": 2,
    "deploy/standalone/compose.yaml": 1,
}
_IMAGE_LINE: Final = re.compile(r"^\s+image: (qdrant/qdrant\S*)\s*$", re.MULTILINE)
_DIGEST: Final = re.compile(r"^qdrant/qdrant:\S+-unprivileged@sha256:[0-9a-f]{64}$")


def read_places() -> dict[str, str]:
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in PLACES}


def image_problems(texts: dict[str, str]) -> list[str]:
    """네 파일의 Qdrant 이미지가 digest까지 같은지 본다. 어긋난 곳을 글로 돌려준다."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for name, count in PLACES.items():
        images = _IMAGE_LINE.findall(texts.get(name, ""))
        if len(images) != count:
            problems.append(f"{name}의 Qdrant 이미지 줄이 {count}개가 아니다: {len(images)}")
        for image in images:
            if _DIGEST.match(image) is None:
                problems.append(f"{name}의 Qdrant 이미지가 digest로 고정되어 있지 않다: {image}")
            seen.setdefault(image, name)
    if len(seen) > 1:
        found = ", ".join(f"{name}: {image}" for image, name in seen.items())
        problems.append(f"Qdrant 이미지가 자리마다 다르다: {found}")
    return problems


def test_이_저장소의_네_자리는_같은_Qdrant_이미지를_가리킨다() -> None:
    assert image_problems(read_places()) == []


def test_한_자리의_digest만_바꾸면_잡는다() -> None:
    texts = read_places()
    name = "compose.eval.yml"
    image = _IMAGE_LINE.findall(texts[name])[0]
    digest = image.rsplit(":", 1)[1]
    texts[name] = texts[name].replace(digest, "0" * len(digest))

    problems = image_problems(texts)

    assert len(problems) == 1
    assert "자리마다 다르다" in problems[0]


def test_digest_없이_태그만_적으면_잡는다() -> None:
    texts = read_places()
    name = "compose.test.yml"
    image = _IMAGE_LINE.findall(texts[name])[0]
    texts[name] = texts[name].replace(image, image.split("@", 1)[0])

    problems = image_problems(texts)

    assert any("digest로 고정되어 있지 않다" in problem for problem in problems)


def test_거울_레지스트리의_이미지와_docker_run은_보지_않는다() -> None:
    texts = read_places()
    texts["compose.test.yml"] += "    image: mirror.example/qdrant/qdrant:latest\n"
    texts[".github/workflows/ci.yml"] += "      - run: docker run qdrant/qdrant:latest\n"

    assert image_problems(texts) == []


def test_줄을_찾지_못하면_잡는다() -> None:
    problems = image_problems({})

    assert len(problems) == len(PLACES)
    assert all("개가 아니다: 0" in problem for problem in problems)
