"""같은 조각으로 사본을 두 번 만들면 낱말 검색의 순서와 점수가 같은지, 지운 조각이 점수에
남는지 본다.

낱말의 무게(드문 낱말일수록 크다)는 Qdrant가 검색할 때 셈한다. 만든 차례를 바꾼 사본 둘을 견준다.
이어서 조각의 5%, 15%, 25%, 50%를 지운 사본을 40초 동안 지켜보며, 무게가 지운 것까지 센 값인지 남은
것만 센 값인지 본다.
"""

import math
import random
import time

import httpx
import rules

WORDS = 400
CHUNKS = 3000
WORD = 50
DELETED = (5, 15, 25, 50)
WATCH_SECONDS = 40
random.seed(7)
TEXTS = [
    (
        f"00000000-0000-4000-8000-{number:012d}",
        random.choices(range(WORDS), weights=[1 / (rank + 1) for rank in range(WORDS)], k=40),
    )
    for number in range(CHUNKS)
]


def fill(http: httpx.Client, name: str, texts: list[tuple[str, list[int]]]) -> None:
    http.delete(f"/collections/{name}")
    http.put(
        f"/collections/{name}",
        json={"vectors": {}, "sparse_vectors": {"words": {"modifier": "idf"}}},
    ).raise_for_status()
    for start in range(0, len(texts), 500):
        points = []
        for identifier, words in texts[start : start + 500]:
            counts = {word: words.count(word) for word in words}
            points.append(
                {
                    "id": identifier,
                    "vector": {
                        "words": {
                            "indices": list(counts),
                            "values": [count * 2.2 / (count + 1.2) for count in counts.values()],
                        }
                    },
                }
            )
        http.put(
            f"/collections/{name}/points", params={"wait": "true"}, json={"points": points}
        ).raise_for_status()


def ask(http: httpx.Client, name: str, words: list[int]) -> list[tuple[str, float]]:
    answer = http.post(
        f"/collections/{name}/points/query",
        json={
            "query": {"indices": words, "values": [1.0] * len(words)},
            "using": "words",
            "limit": 50,
        },
    )
    answer.raise_for_status()
    points = answer.json()["result"]["points"]
    return sorted(((point["id"], point["score"]) for point in points), key=lambda p: (-p[1], p[0]))


def weight(total: int, holding: int) -> float:
    return math.log((total - holding + 0.5) / (holding + 0.5) + 1)


def main() -> None:
    http = rules.client(timeout=60)
    fill(http, "first", TEXTS)
    shuffled = TEXTS[:]
    random.shuffle(shuffled)
    fill(http, "second", shuffled)
    questions = [random.sample(range(WORDS), 4) for _ in range(200)]
    same = sum(
        [round(score, 4) for _, score in ask(http, "first", question)]
        == [round(score, 4) for _, score in ask(http, "second", question)]
        for question in questions
    )
    order = sum(ask(http, "first", q)[:20] == ask(http, "second", q)[:20] for q in questions)
    print(
        f"만든 차례가 다른 사본 둘: 질문 200개 가운데 점수가 같은 질문 {same}개,"
        f" 위 20개의 순서까지 같은 질문 {order}개"
    )
    for name in ("first", "second"):
        http.delete(f"/collections/{name}")
    watch_deleted(http)


def watch_deleted(http: httpx.Client) -> None:
    """지운 몫마다 사본을 따로 만들고, 낱말 하나의 무게가 남은 것만 센 값이 되는 때를 본다."""
    counted_all = weight(CHUNKS, sum(WORD in words for _, words in TEXTS))
    left_only, once, deleted_at = {}, {}, {}
    for share in DELETED:
        fill(http, f"deleted{share}", TEXTS)
        cut = CHUNKS * share // 100
        gone, left = TEXTS[:cut], TEXTS[cut:]
        http.post(
            f"/collections/deleted{share}/points/delete",
            params={"wait": "true"},
            json={"points": [identifier for identifier, _ in gone]},
        ).raise_for_status()
        deleted_at[share] = time.monotonic()
        left_only[share] = weight(len(left), sum(WORD in words for _, words in left))
        assert abs(left_only[share] - counted_all) > 0.005
        # 낱말이 한 번 든 조각의 점수는 그 낱말의 무게와 같다.
        once[share] = {identifier for identifier, words in left if words.count(WORD) == 1}

    def score(share: int) -> float:
        found = ask(http, f"deleted{share}", [WORD])
        return next(value for identifier, value in found if identifier in once[share])

    fixed: dict[int, float] = {}
    until = time.monotonic() + WATCH_SECONDS
    while time.monotonic() < until:
        for share in DELETED:
            if share not in fixed and abs(score(share) - left_only[share]) < 0.001:
                fixed[share] = time.monotonic() - deleted_at[share]
        time.sleep(0.5)
    print(f"낱말 하나의 무게, 조각을 지우기 전 {counted_all:.4f}")
    for share in DELETED:
        when = f"{fixed[share]:.0f}초 뒤부터" if share in fixed else f"{WATCH_SECONDS}초 뒤에도"
        print(
            f"  {share}%를 지움: 남은 것만 세면 {left_only[share]:.4f}, {when} {score(share):.4f}"
        )
        http.delete(f"/collections/deleted{share}")


if __name__ == "__main__":
    main()
