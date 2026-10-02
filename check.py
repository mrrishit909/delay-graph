"""The project's check: the graph answers again in SQL (DuckDB, recursive CTE) from the same flights and legs.

    ./venv/bin/python check.py

Every turn-buffer row, and every root delay's chain length and downstream minutes (28,000+ chains), must equal what
Cypher returned. A root's chain follows the aircraft's NEXT links while each leg leaves 15+ minutes late.
"""
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).parent
R = HERE / "results"


def main():
    con = duckdb.connect()
    con.execute(f"CREATE TABLE f AS SELECT * FROM '{HERE}/data/flights.parquet'")
    con.execute(f"CREATE TABLE l AS SELECT * FROM '{HERE}/data/legs.parquet'")
    turn = con.execute("""
        SELECT CASE WHEN sched_turn_min < 40 THEN '1: under 40' WHEN sched_turn_min < 55 THEN '2: 40-54' WHEN sched_turn_min < 70 THEN '3: 55-69'
                    WHEN sched_turn_min < 90 THEN '4: 70-89' WHEN sched_turn_min < 120 THEN '5: 90-119' ELSE '6: 120 or more' END AS scheduled_turn_min,
               count(*) AS late_arrivals, round(100.0 * avg((b.dep_delay >= 15)::int), 1) AS pct_next_leaves_late,
               round(avg(a.arr_delay - b.dep_delay), 1) AS mean_minutes_absorbed
          FROM l JOIN f a ON a.id = l.from_id JOIN f b ON b.id = l.to_id
         WHERE a.arr_delay >= 15 AND NOT b.cancelled AND b.dep_delay IS NOT NULL GROUP BY 1 ORDER BY 1""").df()
    cy = pd.read_csv(R / "turn_buffer.csv")
    assert turn.reset_index(drop=True).equals(cy[turn.columns].reset_index(drop=True)), (turn, cy)

    chains = con.execute("""
        WITH RECURSIVE roots AS (
            SELECT r.id FROM f r WHERE r.dep_delay >= 60 AND NOT r.cancelled
               AND NOT EXISTS (SELECT 1 FROM l JOIN f p ON p.id = l.from_id WHERE l.to_id = r.id AND p.arr_delay >= 15)),
        walk(root_id, at_id, hops, minutes) AS (
            SELECT id, id, 0, 0.0::DOUBLE FROM roots
            UNION ALL
            SELECT w.root_id, n.id, w.hops + 1, w.minutes + n.dep_delay
              FROM walk w JOIN l ON l.from_id = w.at_id JOIN f n ON n.id = l.to_id
             WHERE n.dep_delay >= 15 AND NOT n.cancelled AND w.hops < 12)
        SELECT root_id, max(hops) AS downstream_flights, arg_max(minutes, hops) AS downstream_delay_min FROM walk GROUP BY 1 ORDER BY 1""").df()
    cyc = pd.read_csv(R / "chains.csv").sort_values("root_id").reset_index(drop=True)
    assert len(chains) == len(cyc) and (chains["root_id"].values == cyc["root_id"].values).all()
    assert (chains["downstream_flights"].values == cyc["downstream_flights"].values).all()
    assert ((chains["downstream_delay_min"] - cyc["downstream_delay_min"]).abs() < 1e-6).all()
    print(f"OK: all {len(turn)} turn-buffer rows and all {len(chains):,} chains (length and downstream minutes) match Cypher exactly")


if __name__ == "__main__":
    main()
