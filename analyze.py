"""Steps 3-4: how delay travels from one flight to the next, asked of the graph in Cypher.

    ./run.sh start && ./venv/bin/python analyze.py   -> results/turn_buffer.csv, chains.csv, chain_lengths.csv,
                                                       root_airports.csv, root_hours.csv, timings.json

(:Flight)-[:NEXT {sched_turn_min}]->(:Flight) links one aircraft's consecutive legs on a day.
A root delay is a departure 60+ minutes late whose aircraft did not arrive late (15+) on its previous leg, or had no
previous leg that day: the delay started here. Its chain is the run of following legs that also left 15+ minutes late.
"""
import json
import time
from pathlib import Path

import pandas as pd
from neo4j import GraphDatabase

HERE = Path(__file__).parent
R = HERE / "results"

TURN = """
MATCH (a:Flight)-[n:NEXT]->(b:Flight)
WHERE a.arr_delay >= 15 AND NOT b.cancelled AND b.dep_delay IS NOT NULL
WITH CASE WHEN n.sched_turn_min < 40 THEN '1: under 40' WHEN n.sched_turn_min < 55 THEN '2: 40-54'
          WHEN n.sched_turn_min < 70 THEN '3: 55-69' WHEN n.sched_turn_min < 90 THEN '4: 70-89'
          WHEN n.sched_turn_min < 120 THEN '5: 90-119' ELSE '6: 120 or more' END AS scheduled_turn_min, a, b
RETURN scheduled_turn_min, count(*) AS late_arrivals,
       round(100.0 * avg(CASE WHEN b.dep_delay >= 15 THEN 1.0 ELSE 0.0 END), 1) AS pct_next_leaves_late,
       round(avg(a.arr_delay - b.dep_delay), 1) AS mean_minutes_absorbed
ORDER BY scheduled_turn_min
"""

CHAINS = """
MATCH (r:Flight)
WHERE r.dep_delay >= 60 AND NOT r.cancelled AND NOT EXISTS { MATCH (p:Flight)-[:NEXT]->(r) WHERE p.arr_delay >= 15 }
OPTIONAL MATCH path = (r)-[:NEXT*1..12]->(:Flight)
WHERE all(n IN tail(nodes(path)) WHERE n.dep_delay >= 15 AND NOT n.cancelled)
WITH r, path ORDER BY length(path) DESC
WITH r, head(collect(path)) AS p
RETURN r.flightId AS root_id, r.origin AS origin, r.sched_dep_min / 60 AS sched_hour, r.dep_delay AS root_delay,
       coalesce(length(p), 0) AS downstream_flights,
       coalesce(reduce(s = 0.0, n IN tail(nodes(p)) | s + n.dep_delay), 0.0) AS downstream_delay_min
"""


def main():
    d = GraphDatabase.driver("bolt://127.0.0.1:7688", auth=None)
    timings = {}
    with d.session() as s:
        t0 = time.perf_counter()
        turn = pd.DataFrame([r.data() for r in s.run(TURN)])
        timings["turn_buffer_seconds"] = round(time.perf_counter() - t0, 2)
        t0 = time.perf_counter()
        ch = pd.DataFrame([r.data() for r in s.run(CHAINS)])
        timings["chains_seconds"] = round(time.perf_counter() - t0, 2)
    d.close()
    turn.to_csv(R / "turn_buffer.csv", index=False)
    ch = ch.sort_values("root_id")
    ch.to_csv(R / "chains.csv", index=False)

    lengths = ch["downstream_flights"].clip(upper=5).value_counts().sort_index()
    pd.DataFrame({"downstream_flights": [str(i) if i < 5 else "5+" for i in lengths.index], "roots": lengths.values,
                  "pct": (100 * lengths / len(ch)).round(1).values}).to_csv(R / "chain_lengths.csv", index=False)
    ch.groupby("origin").agg(roots=("root_id", "size"), downstream_flights=("downstream_flights", "sum"),
                             downstream_delay_min=("downstream_delay_min", "sum")) \
      .sort_values("downstream_flights", ascending=False).head(12).reset_index().to_csv(R / "root_airports.csv", index=False)
    ch["period"] = pd.cut(ch["sched_hour"], [-1, 9, 13, 17, 24], labels=["before 10:00", "10:00-13:59", "14:00-17:59", "18:00 or later"])
    ch.groupby("period", observed=True).agg(roots=("root_id", "size"), mean_downstream_flights=("downstream_flights", "mean"),
                                            pct_spread=("downstream_flights", lambda x: round(100 * (x > 0).mean(), 1))) \
      .round(2).reset_index().to_csv(R / "root_hours.csv", index=False)
    summary = {"roots": len(ch), "roots_that_spread": int((ch["downstream_flights"] > 0).sum()),
               "downstream_flights_delayed": int(ch["downstream_flights"].sum()),
               "downstream_delay_minutes": round(float(ch["downstream_delay_min"].sum())),
               "root_delay_minutes": round(float(ch["root_delay"].sum())), **timings}
    (R / "chains_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(turn.to_string(index=False))
    for f in ["chain_lengths", "root_hours", "root_airports"]:
        print(f"== {f}\n", pd.read_csv(R / f"{f}.csv").to_string(index=False))
    print(summary)


if __name__ == "__main__":
    main()
