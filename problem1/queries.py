import argparse
import json
from datetime import datetime
import psycopg2

def parse_args():
    p = argparse.ArgumentParser(description="Run HW3 Problem1 queries.")
    p.add_argument("--dbname", required=True, help="Database name, e.g., transit")
    p.add_argument("--query", choices=[f"Q{i}" for i in range(1, 11)], help="Which query to run (Q1–Q10)")
    p.add_argument("--all", action="store_true", help="Run all queries")
    p.add_argument("--format", choices=["json", "table"], default="json", help="Output format")
    return p.parse_args()

def connect_db(dbname):
    conn = psycopg2.connect(
        host="db",
        dbname=dbname,
        user="transit",
        password="transit123"
    )
    return conn

def rows_to_dicts(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]

def print_result(query_name, description, rows, fmt="json"):
    if fmt == "json":
        out = {
            "query": query_name,
            "description": description,
            "results": rows,
            "count": len(rows)
        }
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    else:
        if not rows:
            print(f"{query_name}: no results")
            return
        headers = rows[0].keys()
        print(f"{query_name} ({len(rows)} rows):")
        print("\t".join(headers))
        for r in rows:
            print("\t".join(str(v) for v in r.values()))



def q1(conn, line_name, fmt="json"):
    description = f"{line_name} stops in order"
    sql = """
    SELECT 
        s.stop_name, 
        ls.sequence_number AS sequence, 
        ls.time_offset_minutes AS time_offset
    FROM line_stops ls
    JOIN lines l ON l.line_id = ls.line_id
    JOIN stops s ON s.stop_id = ls.stop_id
    WHERE l.line_name = %s
    ORDER BY ls.sequence_number;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (line_name,))
        rows = rows_to_dicts(cur)
    print_result("Q1", description, rows, fmt)

def q2(conn, start_hhmm, end_hhmm, fmt="json"):
    description = f"Trips between {start_hhmm}-{end_hhmm}"
    sql = """
    SELECT 
        t.trip_id, 
        l.line_name, 
        t.scheduled_departure
    FROM trips t
    JOIN lines l ON l.line_id = t.line_id
    WHERE (t.scheduled_departure::time) BETWEEN %s::time AND %s::time
    ORDER BY t.scheduled_departure;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (start_hhmm, end_hhmm))
        rows = rows_to_dicts(cur)
    print_result("Q2", description, rows, fmt)

def q3(conn, fmt="json"):
    description = "Transfer stops served by at least two different lines"
    sql = """
    SELECT 
        s.stop_name, 
        COUNT(DISTINCT ls.line_id) AS line_count
    FROM line_stops ls
    JOIN stops s ON s.stop_id = ls.stop_id
    GROUP BY s.stop_id
    HAVING COUNT(DISTINCT ls.line_id) >= 2
    ORDER BY line_count DESC, s.stop_name;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = rows_to_dicts(cur)
    print_result("Q3", description, rows, fmt)

def q4(conn, trip_id, fmt="json"):
    description = f"Complete route for trip {trip_id} in order"
    sql = """
    SELECT 
        s.stop_name,
        se.scheduled_time,
        se.actual_time
    FROM stop_events se
    JOIN stops s ON s.stop_id = se.stop_id
    WHERE se.trip_id = %s
    ORDER BY se.scheduled_time;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (trip_id,))
        rows = rows_to_dicts(cur)
    print_result("Q4", description, rows, fmt)

def q5(conn, stopA, stopB, fmt="json"):
    description = f"Lines serving both {stopA} and {stopB}"
    sql = """
    SELECT l.line_name
    FROM lines l
    WHERE l.line_id IN (
        SELECT DISTINCT ls1.line_id
        FROM line_stops ls1
        JOIN line_stops ls2 ON ls1.line_id = ls2.line_id
        JOIN stops s1 ON s1.stop_id = ls1.stop_id
        JOIN stops s2 ON s2.stop_id = ls2.stop_id
        WHERE s1.stop_name = %s AND s2.stop_name = %s
    )
    ORDER BY l.line_name;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (stopA, stopB))
        rows = rows_to_dicts(cur)   
    print_result("Q5", description, rows, fmt)

def q6(conn, fmt="json"):
    description = "Average ridership per stop event by line"
    sql = """
    SELECT 
        l.line_name,
        AVG(se.passengers_on + se.passengers_off)::float AS avg_passengers
    FROM stop_events se
    JOIN trips t ON t.trip_id = se.trip_id
    JOIN lines l ON l.line_id = t.line_id
    GROUP BY l.line_name
    ORDER BY avg_passengers DESC, l.line_name;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = rows_to_dicts(cur)
    print_result("Q6", description, rows, fmt)

def q7(conn, fmt="json"):
    description = "Top 10 busiest stops by total activity (on+off)"
    sql = """
    SELECT 
        s.stop_name,
        SUM(se.passengers_on + se.passengers_off) AS total_activity
    FROM stop_events se
    JOIN stops s ON s.stop_id = se.stop_id
    GROUP BY s.stop_id, s.stop_name
    ORDER BY total_activity DESC, s.stop_name
    LIMIT 10;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = rows_to_dicts(cur)
    print_result("Q7", description, rows, fmt)

def q8(conn, late_min, fmt="json"):
    description = f"Count delays by line (> {late_min} minutes)"
    sql = """
    SELECT l.line_name,
           COUNT(*) AS late_count
    FROM stop_events se
    JOIN trips t ON t.trip_id = se.trip_id
    JOIN lines l ON l.line_id = t.line_id
    WHERE se.actual_time > se.scheduled_time + (%s || ' minutes')::interval
    GROUP BY l.line_name
    ORDER BY late_count DESC, l.line_name;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (late_min,))
        rows = rows_to_dicts(cur)
    print_result("Q8", description, rows, fmt)

def q9(conn, late_min, fmt="json"):
    description = f"Trips with {late_min}+ delayed stops"
    sql = """
    SELECT se.trip_id,
           SUM( (se.actual_time > se.scheduled_time + (%s || ' minutes')::interval)::int ) AS late_stops
    FROM stop_events se
    GROUP BY se.trip_id
    HAVING SUM( (se.actual_time > se.scheduled_time + (%s || ' minutes')::interval)::int ) >= %s
    ORDER BY late_stops DESC, se.trip_id;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (late_min, late_min, late_min))
        rows = rows_to_dicts(cur)
    print_result("Q9", description, rows, fmt)

def q10(conn, fmt="json"):
    description = "Stops with above-average ridership"
    sql = """
    WITH per_stop AS (
      SELECT s.stop_id, s.stop_name,
             SUM(se.passengers_on + se.passengers_off) AS total_activity
      FROM stop_events se
      JOIN stops s ON s.stop_id = se.stop_id
      GROUP BY s.stop_id, s.stop_name
    ),
    avg_act AS (
      SELECT AVG(total_activity)::float AS avg_total FROM per_stop
    )
    SELECT p.stop_name, p.total_activity
    FROM per_stop p, avg_act a
    WHERE p.total_activity > a.avg_total
    ORDER BY p.total_activity DESC, p.stop_name;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = rows_to_dicts(cur)
    print_result("Q10", description, rows, fmt)


def main():
    a = parse_args()
    conn = connect_db(a.dbname)
    try:
        dispatch = {
            "Q1": lambda: q1(conn, "Route 20", fmt=a.format),
            "Q2": lambda: q2(conn, "07:00", "09:00", fmt=a.format),
            "Q3": lambda: q3(conn, fmt=a.format),
            "Q4": lambda: q4(conn, "T0001", fmt=a.format),
            # "Q5": lambda: q5(conn, "Wilshire / Veteran", "Le Conte / Broxton", fmt=a.format), # no result
            "Q5": lambda: q5(conn, "Wilshire / Veteran", "Wilshire / Bonsall", fmt=a.format),
            "Q6": lambda: q6(conn, fmt=a.format),
            "Q7": lambda: q7(conn, fmt=a.format),
            "Q8": lambda: q8(conn, 2, fmt=a.format),
            "Q9": lambda: q9(conn, 2, fmt=a.format),
            "Q10": lambda: q10(conn, fmt=a.format),
        }

        if a.all:
            for q in [f"Q{i}" for i in range(1, 11)]:
                print(f"\n=== Running {q} ===")
                dispatch[q]()
        elif a.query:
            dispatch[a.query]()
        else:
            print("Please specify --query Q1–Q10 or --all")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
