# How one late plane delays the rest of its day: a graph of US flights

When a plane lands late, its next flight often leaves late too, and the one after that. This project puts every
domestic flight of June 2026 into a graph database: 607,577 flights, with each aircraft's consecutive legs linked.
Then it asks how delay travels along those links:
- How much scheduled turnaround time stops it?
- How far does one delay ripple?
- Where and when do the spreading delays start?

Build log: https://mrrishit909.github.io/projects/delay-graph/

## Data

Bureau of Transportation Statistics, *Reporting Carrier On-Time Performance*, June 2026: every domestic flight of the
large US airlines, with tail number, scheduled and actual times, and delays. `download.py` fetches it; it is not
committed.

## The graph

![model](charts/01_model.png)

- `(:Flight)-[:NEXT {sched_turn_min}]->(:Flight)` links an aircraft's flight to its next flight the same day, when
  that flight leaves from the airport the first one landed at: 427,664 links.
- `(:Flight)-[:FROM|TO]->(:Airport)`, for 351 airports.

Neo4j Community 2026.09 runs locally (`run.sh`). The graph goes in with `neo4j-admin database import`: 607,928 nodes
and 1,642,818 relationships in 2.7 s.

The scheduled turnaround is the next scheduled departure minus the scheduled arrival. Both are local times at the same
airport, so time zones cancel.

## Steps

| Step | File | What it does |
|---|---|---|
| 1 | `download.py` | the BTS file |
| 2 | `prepare.py` | flights, leg links and the import files (DuckDB) |
| 3 | `run.sh`, `neo4j/conf/neo4j.conf` | project-local Neo4j; bulk import |
| 4 | `analyze.py` | the Cypher queries |
| 5 | `check.py` | every answer rebuilt with a recursive SQL query |
| 6 | `charts.py` | charts |

## Results

**The turnaround decides.** When a plane lands 15+ minutes late, how often does its next flight leave 15+ minutes late?

| Scheduled turnaround | Next flight late |
|---|---|
| under 40 min | 95.5% |
| 40–54 min | 92.0% |
| 55–69 min | 80.6% |
| 70–89 min | 63.3% |
| 90–119 min | 48.3% |
| 120+ min | 41.1% |

Below 55 minutes the next flight leaves even later than the plane arrived: on average 10 to 18 minutes of delay are
*added*. The median scheduled turnaround is 55 minutes.

![turn](charts/02_turn.png)

**One delay, many flights.** A root delay is a departure 60+ minutes late whose plane did not arrive late, so the
delay started with that flight. There were 28,615 of them. 46.3% spread to at least one later flight of the same
aircraft, and between them they delayed 22,113 later departures by 2.44 million minutes. That is 0.52 extra minutes
later in the day for every minute of original delay.

![chains](charts/03_chains.png)

**Morning delays travel furthest.** A root delay before 10:00 spreads to 1.32 later flights on average; one at 18:00 or
later, to 0.15. The day runs out first.

**Where they start.** Dallas/Fort Worth's root delays went on to delay 2,070 later flights, then Chicago O'Hare (1,367)
and Denver (1,064).

![airports](charts/05_airports.png)

## The check

`check.py` rebuilds the turnaround table and every one of the 28,615 chains (length and downstream minutes) from the
same flights and links, with a recursive CTE in DuckDB. All match Cypher exactly.

It is also faster: 0.5 s against Cypher's 1.2 s. At this size the graph database's advantage is how directly
`(r)-[:NEXT*1..12]->()` says "follow this plane's next legs while they stay late", not speed.

## Not done

- One month. Cancellations and diversions end a chain, and overnight links aren't followed.
- Delay is attributed by aircraft only. Crews, gates and connecting passengers also carry delay, and aren't in this data.
- No network-wide model of airport congestion.
