"""rhwp에 묶인 부품의 라이선스를 센다. 제품에 넣어 나눠 줄 수 있는지를 보려는 것이다.

두 가지를 본다. 첫째는 rhwp의 `Cargo.lock`에 적힌 외부 부품마다 공개 색인(deps.dev)이 적은
라이선스다. 잠금 파일에는 시험용 부품과 다른 운영체제용 부품도 있어, 실행 파일에 실제로 든 것보다
넓은 목록이다. rhwp 저장소 안에 든 부품은 색인에 없어 이름만 찍는다. 그 라이선스는 릴리스의
`notices/`에 있고 손으로 읽었다.

둘째는 rhwp가 글자 폭을 뽑은 Nimbus Roman 글꼴 파일 넷이, 같은 글꼴을 OFL로도 나눠 주는 저장소의
파일과 같은지다. 글꼴은 받지 않고 두 저장소가 적어 둔 SHA-256만 견준다.

- `external`: 외부 부품의 수, `inside`: rhwp 저장소 안에 든 부품의 수
- `license`: 라이선스 표기마다 외부 부품의 수
- `strong`: 표기에 GPL이나 MPL이 나오는 외부 부품
- `strong_only`: 그 가운데 다른 라이선스를 고를 수 없는 것의 수
- `font`: 글꼴 파일마다 두 저장소의 해시가 같은지

인터넷에 접속한다. 보내는 것은 공개 부품의 이름과 번호뿐이다. 저장소 루트에서 친다.

    uv run python -I -X utf8 .scratch/hwp-binary/probes/other-parsers/rhwp_licenses.py
"""

import hashlib
import json
import tomllib
import urllib.request
from collections import Counter
from typing import Final

RHWP: Final = "https://raw.githubusercontent.com/edwardkim/rhwp/v0.9.3"
OFL_FONTS: Final = (
    "https://raw.githubusercontent.com/twardoch/urw-core35-fonts"
    "/a082838f2d2fabd376db60a50708a73cb13c1995"
)
INDEX: Final = "https://api.deps.dev/v3alpha/versionbatch"
AGENT: Final = {"User-Agent": "license-check"}


def _read(url: str, body: bytes | None = None) -> bytes:
    headers = AGENT if body is None else AGENT | {"Content-Type": "application/json"}
    request = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read()


def _licenses(crates: list[tuple[str, str]]) -> dict[str, str]:
    """색인은 한 번에 100개씩 답하므로 다음 장이 없을 때까지 이어 받는다."""
    asked = [{"versionKey": {"system": "CARGO", "name": n, "version": v}} for n, v in crates]
    found: dict[str, str] = {}
    token = ""
    while True:
        page = json.loads(
            _read(INDEX, json.dumps({"requests": asked, "pageToken": token}).encode())
        )
        for item in page["responses"]:
            key = item["request"]["versionKey"]
            names = item.get("version", {}).get("licenses", [])
            found[f"{key['name']} {key['version']}"] = " AND ".join(names) or "(없음)"
        token = page.get("nextPageToken", "")
        if not token:
            return found


def _strong(name: str) -> bool:
    return "GPL" in name or "MPL" in name


def _no_choice(expression: str) -> bool:
    """`AND`로 이은 조각 가운데 하나라도 고를 수 있는 라이선스가 모두 GPL이나 MPL인가."""
    return any(all(map(_strong, part.split(" OR "))) for part in expression.split(" AND "))


def main() -> None:
    lock = _read(f"{RHWP}/Cargo.lock")
    packages = tomllib.loads(lock.decode())["package"]
    external = [(p["name"], p["version"]) for p in packages if "source" in p]
    inside = sorted(p["name"] for p in packages if "source" not in p)
    digest = hashlib.sha256(lock).hexdigest()
    print(f"rhwp=v0.9.3 lock_sha256={digest} external={len(external)} inside={len(inside)}")
    found = _licenses(external)
    if len(found) != len(external):
        raise ValueError(f"색인이 답한 부품이 {len(found)}개뿐이다")
    for expression, count in sorted(Counter(found.values()).items(), key=lambda i: (-i[1], i[0])):
        print(f"license {count} {expression}")
    for crate, expression in sorted(found.items()):
        if _strong(expression):
            print(f"strong {crate}: {expression}")
    print(f"strong_only={sum(map(_no_choice, found.values()))}")
    print("inside", *inside)

    source = json.loads(_read(f"{RHWP}/data/font-metrics/nimbus-roman/source.json"))
    listed = _read(f"{OFL_FONTS}/docs/fonts.sha256").decode().split()
    digests = dict(zip(listed[1::2], listed[::2], strict=True))
    for program in source["programs"]:
        print(f"font {program['file']} same={digests.get(program['file']) == program['sha256']}")


if __name__ == "__main__":
    main()
