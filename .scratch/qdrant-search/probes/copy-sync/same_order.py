"""같은 조각으로 사본을 두 번 만들면 낱말 검색의 순서와 점수가 같은지, 지운 조각이 점수에
남는지 본다.

낱말의 무게(드문 낱말일수록 크다)는 Qdrant가 지금 든 조각의 수로 셈한다. 만든 차례를 바꾼 사본 둘과,
조각을 많이 지운 사본, 지운 것을 뺀 채 새로 만든 사본을 견준다.
"""

import math
import random

import httpx
import rules

WORDS = 400
CHUNKS = 3000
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

    gone = {identifier for identifier, _ in TEXTS[: CHUNKS // 2]}
    http.post(
        "/collections/first/points/delete", params={"wait": "true"}, json={"points": sorted(gone)}
    ).raise_for_status()
    left = [text for text in TEXTS if text[0] not in gone]
    fill(http, "third", left)
    same = sum(
        [round(score, 4) for _, score in ask(http, "first", question)]
        == [round(score, 4) for _, score in ask(http, "third", question)]
        for question in questions
    )
    word = 50
    holding_all = sum(word in words for _, words in TEXTS)
    holding_left = sum(word in words for _, words in left)
    unit = 2.2 / 2.2
    print(
        f"절반을 지운 사본과 새로 만든 사본: 점수가 같은 질문 200개 가운데 {same}개."
        f" 낱말 하나의 무게, 지운 것까지 세면 {weight(CHUNKS, holding_all) * unit:.4f},"
        f" 남은 것만 세면 {weight(len(left), holding_left) * unit:.4f}"
    )
    once = {identifier for identifier, words in left if words.count(word) == 1}
    for name in ("first", "third"):
        scores = [score for identifier, score in ask(http, name, [word]) if identifier in once]
        print(f"  {name}: 그 낱말이 한 번 든 조각의 점수 {scores[0]:.4f}")
    for name in ("first", "second", "third"):
        http.delete(f"/collections/{name}")


if __name__ == "__main__":
    main()
