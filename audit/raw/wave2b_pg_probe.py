"""One-off probe of live cosine scores. Not part of the suite."""

from __future__ import annotations

import asyncio
import math
import os

import asyncpg

from app.memory.migrate import apply_migrations
from app.memory.storage import FakeMemoryStorage, MemoryFactStorage, NewFact

DIM = 1024


def pad(*head: float) -> tuple[float, ...]:
    return tuple(list(head) + [0.0] * (DIM - len(head)))


def unit_at(cosine: float) -> tuple[float, ...]:
    return pad(cosine, math.sqrt(max(0.0, 1.0 - cosine * cosine)))


def literal(values: tuple[float, ...]) -> str:
    return "[" + ",".join(repr(item) for item in values) + "]"


async def main() -> None:
    pool = await asyncpg.create_pool(os.environ["WAVE2B_PG_DSN"], min_size=1, max_size=2)
    assert pool is not None
    async with pool.acquire() as conn:
        await apply_migrations(conn)
        await conn.execute("TRUNCATE memory_facts CASCADE")
        query = pad(1.0)
        for name, cosine in (("below", 0.349), ("equal", 0.35), ("above", 0.351)):
            score = await conn.fetchval(
                "SELECT 1 - ($1::vector <=> $2::vector)",
                literal(unit_at(cosine)),
                literal(query),
            )
            print(name, "constructed", cosine, "pg", float(score), "delta", float(score) - cosine)
    store = MemoryFactStorage(pool, dim=DIM)
    fake = FakeMemoryStorage(dim=DIM)
    query = pad(1.0)
    for name, cosine in (("below", 0.349), ("equal", 0.35), ("above", 0.351)):
        embedding = unit_at(cosine)
        await store.add(NewFact(7, name, embedding, "baai/bge-m3", "dialogue"), facts_limit=10)
        await fake.add(NewFact(7, name, embedding, "baai/bge-m3", "dialogue"), facts_limit=10)
    sql = await store.nearest(7, query, limit=10, min_cosine=0.35)
    fake_hits = await fake.nearest(7, query, limit=10, min_cosine=0.35)
    print("sql", [(row.fact, score) for row, score in sql])
    print("fake", [(row.fact, score) for row, score in fake_hits])
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
