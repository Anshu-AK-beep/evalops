import asyncio, json, sys, time
import httpx
import os

URL, N, C = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
LABEL = sys.argv[4] if len(sys.argv) > 4 else "run"

def payload(i):
    return {
        "project": f"bench-{LABEL}",
        "prompt": "What is the notice period for terminating the agreement?",
        "context": ["Section 8.2: either party may terminate with 90 days written notice."],
        "response": "Either party can terminate with 90 days written notice.",
        "model": "bench-model",
        "session_id": f"bench-{i}",
        "latency_ms": 100,
    }

async def main():
    sem = asyncio.Semaphore(C)
    lat, statuses, bodies = [], [], []
    async with httpx.AsyncClient(timeout=float(os.environ.get("BENCH_TIMEOUT", "300"))) as client:
        async def one(i):
            async with sem:
                t0 = time.perf_counter()
                try:
                    r = await client.post(URL, json=payload(i))
                    statuses.append(r.status_code)
                    if r.status_code >= 400 and len(bodies) < 3:
                        bodies.append(r.text[:200])
                except Exception as e:
                    statuses.append(type(e).__name__)
                lat.append((time.perf_counter() - t0) * 1000)
        t_start = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(N)))
        wall = time.perf_counter() - t_start
    ok = [s for s in statuses if s == 201]
    lat.sort()
    pct = lambda p: lat[min(len(lat) - 1, int(p / 100 * len(lat)))]
    print(f"{LABEL}: N={N} C={C} ok={len(ok)} errors={N - len(ok)} wall_s={wall:.1f}")
    print(f"latency_ms p50={pct(50):.0f} p95={pct(95):.0f} max={lat[-1]:.0f} throughput_rps={len(ok) / wall:.2f}")
    if bodies:
        print("first error bodies:", bodies)
    json.dump({"label": LABEL, "N": N, "C": C, "ok": len(ok), "wall_s": wall, "lat_ms": lat},
              open(f"bench/result_{LABEL}.json", "w"))

asyncio.run(main())