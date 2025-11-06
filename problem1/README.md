# HW3 problem1

## 1. Schema Decisions -- Natural vs Surrogate Keys

This project uses **surrogate keys** (`line_id`, `stop_id`, `trip_id`,
`event_id`) for all major tables instead of natural keys.\
Natural identifiers like `line_name` or `stop_name` are not always
unique---different lines may share the same stop name but represent
distinct physical locations or directions.\
Surrogate keys ensure **referential integrity**, simplify joins, and
remain stable even if names change.

## 2. Constraints -- CHECK / UNIQUE Constraints

To maintain data integrity, several constraints were added:

-   **Primary Keys** -- every table has its own PK.
-   **Foreign Keys**
    -   `line_stops.line_id → lines.line_id`
    -   `line_stops.stop_id → stops.stop_id`
    -   `trips.line_id → lines.line_id`
    -   `stop_events.trip_id → trips.trip_id`
    -   `stop_events.stop_id → stops.stop_id`
-   **CHECK Constraints**
    -   `CHECK(vehicle_type IN ('rail', 'bus'))` in `lines`
    -   `CHECK(latitude IS NULL OR (latitude BETWEEN -90 AND 90))` in `stops`
    -   `CHECK(longitude IS NULL OR (longitude BETWEEN -180 AND 180))` in `stops`
    -   `CHECK(time_offset_minutes IS NULL OR time_offset_minutes >= 0)` in `line_stops`
    -   `CHECK(sequence_number > 0)` in `line_stops`
    -   `CHECK(passengers_on ≥ 0` AND `CHECK(passengers_off ≥ 0)` in
        `stop_events`
-   **UNIQUE Constraints**
    -   `UNIQUE(line_name)` in `lines`
    -   `UNIQUE(stop_name)` in `stops`
    -   `UNIQUE(line_id, sequence_number)` in `line_stops`

## 3. Complex Query -- Which was hardest and why

The most challenging query was **Q9 -- Trips with 2 or more delayed
stops**.\
It required joining `stop_events`, `trips`, and `lines`, filtering on
computed time differences, grouping by trip ID, and applying
`HAVING COUNT > 2`.\
This query demanded both logical complexity and performance
optimization.

## 4. Foreign Keys -- Invalid Data They Prevent

Example 1 -- Prevent non-existent trip reference:

``` sql
INSERT INTO stop_events (trip_id, stop_id, scheduled_time)
VALUES ('T9999', 1, '2025-10-01 07:00:00');
```

Rejected because `trip_id='T9999'` does not exist in `trips`.

Example 2 -- Prevent invalid line reference:

``` sql
INSERT INTO line_stops (line_id, stop_id, sequence)
VALUES ('L999', 10, 1);
```

Rejected due to `FOREIGN KEY (line_id) REFERENCES lines(line_id)`.

## 5. When Relational -- Why SQL is good for this domain

Transit data is inherently **relational**:\
lines → trips → stop events form 1-to-many chains, while lines ↔ stops
form many-to-many relationships.\
SQL is ideal for this domain because it supports joins, aggregations,
and integrity constraints efficiently.\
Relational databases ensure consistency, enforce relationships, and make
analysis (e.g., busiest stops, delayed lines) straightforward.
