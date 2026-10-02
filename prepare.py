"""Steps 1-2: June 2026 US domestic flights (BTS on-time data) -> flights, and the links between one aircraft's legs.

    ./venv/bin/python prepare.py   -> data/import/*.csv (for neo4j-admin import), data/flights.parquet, data/legs.parquet,
                                     results/prepare.json

A leg link joins a flight to the same aircraft's next flight that day, when it leaves from the airport the first one
landed at. The scheduled turn is the next scheduled departure minus the scheduled arrival: both are local times at the
same airport, so time zones cancel. Cancelled and diverted flights end a chain.
"""
import json
from pathlib import Path

import duckdb

HERE = Path(__file__).parent
RAW = next((HERE / "data" / "raw").glob("On_Time_*2026_6.csv"))
IMP = HERE / "data" / "import"


def main():
    IMP.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    hhmm = lambda c: f"(TRY_CAST({c} AS INTEGER) // 100 % 24) * 60 + TRY_CAST({c} AS INTEGER) % 100"     # 2400 means midnight
    con.execute(f"""
        CREATE TABLE flights AS
        SELECT row_number() OVER (ORDER BY FlightDate, Reporting_Airline, Flight_Number_Reporting_Airline, Origin) AS id,
               FlightDate::DATE AS day, Reporting_Airline AS airline, Flight_Number_Reporting_Airline AS flight_no, Tail_Number AS tail,
               Origin AS origin, Dest AS dest, {hhmm('CRSDepTime')} AS sched_dep_min, {hhmm('CRSArrTime')} AS sched_arr_min,
               TRY_CAST(DepDelay AS DOUBLE) AS dep_delay, TRY_CAST(ArrDelay AS DOUBLE) AS arr_delay,
               TRY_CAST(LateAircraftDelay AS DOUBLE) AS late_aircraft_delay,
               TRY_CAST(Cancelled AS DOUBLE) = 1 AS cancelled, TRY_CAST(Diverted AS DOUBLE) = 1 AS diverted
          FROM read_csv('{RAW}', all_varchar = true, header = true)""")
    con.execute("""
        CREATE TABLE legs AS
        WITH o AS (SELECT *, lead(id) OVER w AS next_id, lead(origin) OVER w AS next_origin, lead(sched_dep_min) OVER w AS next_dep,
                          lead(day) OVER w AS next_day
                     FROM flights WHERE tail IS NOT NULL AND tail <> ''
                   WINDOW w AS (PARTITION BY tail ORDER BY day, sched_dep_min, id))
        SELECT id AS from_id, next_id AS to_id, next_dep - sched_arr_min AS sched_turn_min
          FROM o
         WHERE next_id IS NOT NULL AND next_day = day AND next_origin = dest
           AND sched_arr_min > sched_dep_min                              -- arrives the same day it left
           AND next_dep - sched_arr_min BETWEEN 0 AND 360
           AND NOT cancelled AND NOT diverted""")
    con.execute(f"COPY flights TO '{HERE / 'data' / 'flights.parquet'}' (FORMAT parquet)")
    con.execute(f"COPY legs TO '{HERE / 'data' / 'legs.parquet'}' (FORMAT parquet)")

    # neo4j-admin import files: header row with :ID / :START_ID / :END_ID / :TYPE and typed properties
    con.execute(f"""COPY (SELECT id AS "flightId:ID(Flight)", day::VARCHAR AS "day", airline, flight_no, tail, origin, dest,
                                 sched_dep_min AS "sched_dep_min:int", dep_delay AS "dep_delay:double", arr_delay AS "arr_delay:double",
                                 late_aircraft_delay AS "late_aircraft_delay:double", cancelled AS "cancelled:boolean", diverted AS "diverted:boolean"
                            FROM flights) TO '{IMP / 'flights.csv'}' (HEADER)""")
    con.execute(f"""COPY (SELECT DISTINCT a AS "code:ID(Airport)" FROM (SELECT origin AS a FROM flights UNION SELECT dest FROM flights))
                    TO '{IMP / 'airports.csv'}' (HEADER)""")
    con.execute(f"""COPY (SELECT from_id AS ":START_ID(Flight)", to_id AS ":END_ID(Flight)", sched_turn_min AS "sched_turn_min:int", 'NEXT' AS ":TYPE"
                            FROM legs) TO '{IMP / 'next.csv'}' (HEADER)""")
    con.execute(f"""COPY (SELECT id AS ":START_ID(Flight)", origin AS ":END_ID(Airport)", 'FROM' AS ":TYPE" FROM flights) TO '{IMP / 'from.csv'}' (HEADER)""")
    con.execute(f"""COPY (SELECT id AS ":START_ID(Flight)", dest AS ":END_ID(Airport)", 'TO' AS ":TYPE" FROM flights) TO '{IMP / 'to.csv'}' (HEADER)""")

    s = con.execute("""SELECT (SELECT count(*) FROM flights) AS flights, (SELECT count(*) FROM flights WHERE cancelled) AS cancelled,
                              (SELECT count(*) FROM flights WHERE diverted) AS diverted, (SELECT count(DISTINCT tail) FROM flights) AS aircraft,
                              (SELECT count(DISTINCT origin) FROM flights) AS airports, (SELECT count(*) FROM legs) AS leg_links,
                              (SELECT median(sched_turn_min) FROM legs) AS median_sched_turn_min""").df().iloc[0].to_dict()
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "prepare.json").write_text(json.dumps({k: (int(v) if float(v).is_integer() else float(v)) for k, v in s.items()}, indent=2) + "\n")
    print(s)


if __name__ == "__main__":
    main()
