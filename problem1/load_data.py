# load_data.py：
#   python load_data.py --host db --port 5432 --dbname transit --user transit --password transit123 --datadir /app/data --schema schema.sql
# 本机直连（docker 映射到 localhost:5432）：
#   python load_data.py --host localhost --port 5432 --dbname transit --user transit --password transit123 --datadir ./data --schema schema.sql

import argparse
import csv
import os
from pathlib import Path
from datetime import datetime

import psycopg2
from psycopg2.extras import execute_values

# parse command line arguments
def parse_args():
    p = argparse.ArgumentParser(description="Load HW3 Problem1 CSV data into PostgreSQL.")
    p.add_argument("--host", required=True)
    p.add_argument("--port", type=int, default=5432)
    p.add_argument("--dbname", required=True)
    p.add_argument("--user", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--datadir", required=True, help="Path to directory containing CSV files")
    p.add_argument("--schema", default="schema.sql", help="Path to schema.sql")
    return p.parse_args()

# connect to the PostgreSQL database
def connect_db(args):
    conn = psycopg2.connect(
        host=args.host,
        port=args.port,
        dbname=args.dbname,
        user=args.user,
        password=args.password,
    )
    conn.autocommit = False  # close auto commit, ensure transaction control
    return conn

# run the schema SQL to create tables
def run_schema(conn, schema_path):
    print(f"Creating schema from: {schema_path}")
    with conn.cursor() as cur, open(schema_path, "r", encoding="utf-8") as f:
        cur.execute(f.read())
    conn.commit()
    
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name 
            FROM information_schema.tables
            WHERE table_schema='public'
            ORDER BY table_name;
        """)
        tables = [row[0] for row in cur.fetchall()]
    print(f"Tables created: " + ", ".join(tables))

def load_lines(conn, datadir):
    path = Path(datadir) / "lines.csv"
    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            line_name = r["line_name"].strip()
            vehicle_type = r["vehicle_type"].strip()
            rows.append((line_name, vehicle_type))
    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO lines (line_name, vehicle_type)
            VALUES %s
            ON CONFLICT (line_name) DO NOTHING
            """,
            rows,
        )
    conn.commit()
    print(f"Loading {path}... {len(rows):,} rows")
    return len(rows)

def load_stops(conn, datadir):
    path = Path(datadir) / "stops.csv"
    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            stop_name = r["stop_name"].strip()
            lat = r["latitude"].strip()
            lon = r["longitude"].strip()
            lat_val = float(lat) if lat else None
            lon_val = float(lon) if lon else None
            rows.append((stop_name, lat_val, lon_val))
    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO stops (stop_name, latitude, longitude)
            VALUES %s
            ON CONFLICT (stop_name) DO NOTHING
            """,
            rows,
        )
    conn.commit()
    print(f"Loading {path}... {len(rows):,} rows")
    return len(rows)

# line name -> id  (map)
def _build_line_name_to_id(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT line_id, line_name FROM lines;")
        return {name: lid for (lid, name) in cur.fetchall()}

# stop name -> id  (map)
def _build_stop_name_to_id(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT stop_id, stop_name FROM stops;")
        return {name: sid for (sid, name) in cur.fetchall()}

def load_line_stops(conn, datadir):
    path = Path(datadir) / "line_stops.csv"
    line_map = _build_line_name_to_id(conn)
    stop_map = _build_stop_name_to_id(conn)

    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            line_name = r["line_name"].strip()
            stop_name = r["stop_name"].strip()
            seq = int(r["sequence"].strip())
            toffset = r.get("time_offset", "").strip()
            toffset_val = int(toffset) if toffset != "" else None

            if line_name not in line_map:
                raise ValueError(f"line_name not found in lines: {line_name}")
            if stop_name not in stop_map:
                raise ValueError(f"stop_name not found in stops: {stop_name}")

            rows.append((line_map[line_name], stop_map[stop_name], seq, toffset_val))

    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO line_stops (line_id, stop_id, sequence_number, time_offset_minutes)
            VALUES %s
            ON CONFLICT (line_id, stop_id) DO NOTHING
            """,
            rows,
        )
    conn.commit()
    print(f"Loading {path}... {len(rows):,} rows")
    return len(rows)

def load_trips(conn, datadir):
    path = Path(datadir) / "trips.csv"
    line_map = _build_line_name_to_id(conn)

    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            trip_id = r["trip_id"].strip()
            line_name = r["line_name"].strip()
            scheduled_departure = r["scheduled_departure"].strip()
            vehicle_id = r.get("vehicle_id", "").strip() or None

            if line_name not in line_map:
                raise ValueError(f"line_name not found in lines: {line_name}")

            rows.append((trip_id, line_map[line_name], scheduled_departure, vehicle_id))

    with conn.cursor() as cur:
        execute_values( # bulk insert
            cur,
            """
            INSERT INTO trips (trip_id, line_id, scheduled_departure, vehicle_id)
            VALUES %s
            ON CONFLICT (trip_id) DO NOTHING
            """,
            rows,
        )
    conn.commit()
    print(f"Loading {path}... {len(rows):,} rows")
    return len(rows)

def load_stop_events(conn, datadir):
    path = Path(datadir) / "stop_events.csv"
    stop_map = _build_stop_name_to_id(conn)

    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            trip_id = r["trip_id"].strip()
            stop_name = r["stop_name"].strip()
            sched = r["scheduled"].strip()
            actual = r["actual"].strip()
            pon = int(r["passengers_on"]) if r["passengers_on"] else 0
            poff = int(r["passengers_off"]) if r["passengers_off"] else 0

            if stop_name not in stop_map:
                raise ValueError(f"stop_name not found in stops: {stop_name}")

            rows.append((trip_id, stop_map[stop_name], sched, actual, pon, poff))

    with conn.cursor() as cur:
        BATCH = 5000
        total = 0
        for i in range(0, len(rows), BATCH):
            chunk = rows[i:i+BATCH]
            execute_values(
                cur,
                """
                INSERT INTO stop_events (trip_id, stop_id, scheduled_time, actual_time, passengers_on, passengers_off)
                VALUES %s
                ON CONFLICT (trip_id, stop_id, scheduled_time) DO NOTHING
                """,
                chunk,
            )
            total += len(chunk)
        # print(f"Inserted/kept stop_events: {total}")
    conn.commit()
    print(f"Loading {path}... {len(rows):,} rows")
    return len(rows)

def main():
    args = parse_args()
    print(f"Connecting to {args.dbname}@{args.host}")
    conn = connect_db(args)
    total_rows = 0
    try:
        run_schema(conn, args.schema)
        total_rows += load_lines(conn, args.datadir)
        total_rows += load_stops(conn, args.datadir)
        total_rows += load_line_stops(conn, args.datadir)
        total_rows += load_trips(conn, args.datadir)
        total_rows += load_stop_events(conn, args.datadir)
        print(f"\nTotal: {total_rows:,} rows loaded")
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] {e}")
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    main()
