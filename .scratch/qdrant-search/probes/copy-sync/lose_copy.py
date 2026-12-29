"""Qdrant의 데이터를 통째로 잃거나 일부만 어긋났을 때 되살린다. 조각 10만 개를 견주는 시간도
잰다.

1. 컬렉션을 지운 뒤 모든 문서에 표시를 하고 남은 표시를 비우면 원본과 같아지는지 본다.
2. 표시 없이 사본만 망가뜨린 뒤(조각 몇 개를 지우고, 없는 조각을 넣고, 그룹을 바꾼다) 둘을 견주어
   다른 문서에만 표시를 하고 비우면 같아지는지 본다.
3. 벡터를 넣지 않은 조각 10만 개에서 견주기만 하는 데 드는 시간을 잰다.
"""

import time
import uuid

import rules
from break_things import compare

COUNT = 100_000


def mark_all(connection: rules.psycopg.Connection) -> None:
    connection.execute(
        "INSERT INTO marks SELECT DISTINCT document_id, nextval('mark_numbers') FROM"
        " (SELECT DISTINCT document_id FROM chunks) AS d ON CONFLICT (document_id)"
        " DO UPDATE SET number = excluded.number"
    )


def mark_different(connection: rules.psycopg.Connection, http: rules.httpx.Client) -> int:
    original, copy = rules.original_content(connection), rules.copy_content(http)
    different = {
        content[0]
        for key in original.keys() | copy.keys()
        if original.get(key) != copy.get(key)
        for content in (original.get(key), copy.get(key))
        if content is not None
    }
    for document in different:
        rules.mark(connection, document)
    return len(different)


def main() -> None:
    connection, http = rules.connect(), rules.client(timeout=60)
    connection.execute(rules.SCHEMA)
    rules.create_collection(http)
    for document in range(200):
        rules.write_chunks(connection, document, rules.new_chunks(document, 0, document % 4, 5))
    rules.drain(connection, http)

    rules.create_collection(http)
    print("컬렉션을 잃음:", compare(connection, http))
    began = time.perf_counter()
    mark_all(connection)
    rules.drain(connection, http)
    print(f"모두 다시 채움({time.perf_counter() - began:.1f}초):", compare(connection, http))

    some = list(rules.original_content(connection))
    http.post(
        f"/collections/{rules.COLLECTION}/points/delete",
        params={"wait": "true"},
        json={"points": some[:7]},
    ).raise_for_status()
    http.post(
        f"/collections/{rules.COLLECTION}/points/payload",
        params={"wait": "true"},
        json={"payload": {"group": 9}, "points": some[100:103]},
    ).raise_for_status()
    rules.put_points(http, [(uuid.uuid4(), 7, 0, 0, 1, ["유령"], [1.0] * rules.DIMENSIONS)])
    print("표시 없이 망가뜨림:", compare(connection, http))
    marked = mark_different(connection, http)
    rules.drain(connection, http)
    print(f"견주어 문서 {marked}개에 표시하고 비움:", compare(connection, http))

    connection.execute("TRUNCATE chunks, marks")
    connection.execute(
        "INSERT INTO chunks SELECT gen_random_uuid(), n / 20, 0, mod(n, 20), mod(n, 4), '{}', '{}'"
        " FROM generate_series(0, %s) AS n",
        (COUNT - 1,),
    )
    http.delete(f"/collections/{rules.COLLECTION}")
    http.put(f"/collections/{rules.COLLECTION}", json={"vectors": {}}).raise_for_status()
    rows = list(rules.original_content(connection).items())
    for start in range(0, COUNT, 5000):
        http.put(
            f"/collections/{rules.COLLECTION}/points",
            params={"wait": "true"},
            json={
                "points": [
                    {
                        "id": key,
                        "vector": {},
                        "payload": {"document": content[0], "group": content[1]},
                    }
                    for key, content in rows[start : start + 5000]
                ]
            },
        ).raise_for_status()
    began = time.perf_counter()
    result = compare(connection, http)
    print(f"조각 {COUNT:,}개 견주기 {time.perf_counter() - began:.1f}초:", result)


if __name__ == "__main__":
    main()
