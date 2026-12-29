"""서로 다른 낱말이 같은 번호(crc32)를 받는지 센다.

평가 세트를 색인한 조각 표의 키워드 열에 든 낱말(Kiwi가 나눈 것을 PostgreSQL이 적은 모양)로 실제로
세고, 낱말이 더 많아지면 몇 쌍이 겹칠지는 셈으로 낸다.
"""

import zlib
from collections import defaultdict

import psycopg

URL = "postgresql://rag:probe@127.0.0.1:55440/rag_eval_real"


def main() -> None:
    with psycopg.connect(URL, autocommit=True) as connection:
        chunks = connection.execute("SELECT count(*) FROM chunks").fetchone()
        words = [
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT u.lexeme FROM chunks c, unnest(c.keywords) AS u"
            ).fetchall()
        ]
        average = connection.execute(
            "SELECT avg(n), min(n), max(n), percentile_cont(0.5) WITHIN GROUP (ORDER BY n) FROM ("
            " SELECT (SELECT sum(cardinality(u.positions)) FROM unnest(c.keywords) AS u) AS n"
            " FROM chunks c) AS lengths"
        ).fetchone()
        capped = connection.execute(
            "SELECT count(*) FROM chunks c, unnest(c.keywords) AS u"
            " WHERE cardinality(u.positions) > 254"
        ).fetchone()
    numbers: dict[int, list[str]] = defaultdict(list)
    for word in words:
        numbers[zlib.crc32(word.encode())].append(word)
    shared = [group for group in numbers.values() if len(group) > 1]
    print(
        f"조각 {chunks[0] if chunks else 0}개, 서로 다른 낱말 {len(words)}개,"
        f" 같은 번호를 받은 낱말 묶음 {len(shared)}개"
    )
    if average:
        print(
            f"조각 하나의 낱말 수: 평균 {float(average[0]):.1f}, 가장 짧은 것 {average[1]},"
            f" 가장 긴 것 {average[2]}, 가운데 값 {average[3]:.0f}"
        )
    print(f"한 조각에서 한 낱말의 자리가 255개를 채운 것: {capped[0] if capped else 0}개")
    for many in (len(words), 100_000, 500_000, 1_000_000):
        pairs = many * (many - 1) / 2 / 2**32
        print(f"셈: 서로 다른 낱말이 {many:,}개면 겹치는 쌍은 평균 {pairs:.2f}개")


if __name__ == "__main__":
    main()
