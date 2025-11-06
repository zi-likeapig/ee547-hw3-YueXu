CREATE TABLE IF NOT EXISTS lines (
    line_id SERIAL PRIMARY KEY,  -- or use line_name as natural key?
    line_name VARCHAR(50) NOT NULL UNIQUE,
    vehicle_type VARCHAR(10) NOT NULL CHECK (vehicle_type IN ('rail', 'bus'))
);



CREATE TABLE IF NOT EXISTS stops (
    stop_id SERIAL PRIMARY KEY,
    stop_name VARCHAR(100) NOT NULL UNIQUE,
    latitude DECIMAL(9,6) CHECK (latitude  IS NULL OR (latitude  BETWEEN -90  AND 90)),
    longitude DECIMAL(9,6) CHECK (longitude  IS NULL OR (longitude  BETWEEN -180  AND 180))
);



CREATE TABLE IF NOT EXISTS line_stops (
    line_id INT NOT NULL,
    stop_id INT NOT NULL,
    sequence_number INT NOT NULL CHECK (sequence_number > 0),
    time_offset_minutes INT CHECK (time_offset_minutes IS NULL OR time_offset_minutes >= 0),

    PRIMARY KEY (line_id, stop_id),
    UNIQUE (line_id, sequence_number),

    FOREIGN KEY (line_id) REFERENCES lines(line_id),
    FOREIGN KEY (stop_id) REFERENCES stops(stop_id)
);

-- stops for a line in order of sequence_number
CREATE INDEX IF NOT EXISTS idx_line_stops_line_seq
    ON line_stops (line_id, sequence_number);



CREATE TABLE IF NOT EXISTS trips (
    trip_id VARCHAR(20) PRIMARY KEY,
    line_id INT NOT NULL,
    scheduled_departure TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    vehicle_id VARCHAR(40) NOT NULL,

    FOREIGN KEY (line_id) REFERENCES lines(line_id)
);

-- trips ordered by scheduled departure time
CREATE INDEX IF NOT EXISTS idx_trips_sched
    ON trips (scheduled_departure);



CREATE TABLE IF NOT EXISTS stop_events (
    trip_id VARCHAR(20) NOT NULL,
    stop_id INT NOT NULL,
    scheduled_time   TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    actual_time      TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    passengers_on    INTEGER NOT NULL DEFAULT 0 CHECK (passengers_on >= 0),
    passengers_off   INTEGER NOT NULL DEFAULT 0 CHECK (passengers_off >= 0),

    PRIMARY KEY (trip_id, stop_id, scheduled_time),

    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE,
    FOREIGN KEY (stop_id) REFERENCES stops(stop_id)
);

-- stop events for a trip ordered by scheduled time
CREATE INDEX IF NOT EXISTS idx_stop_events_trip_sched
    ON stop_events (trip_id, scheduled_time);

-- cluster stop events by stop_id (sorted by stop_id)
CREATE INDEX IF NOT EXISTS idx_stop_events_stop
    ON stop_events (stop_id);

-- cluster stop events by actual_time (sorted by actual_time)
CREATE INDEX IF NOT EXISTS idx_stop_events_actual 
    ON stop_events (actual_time);