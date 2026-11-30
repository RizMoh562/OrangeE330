-- ==============================================================================
-- TEST SCHEMA FOR ISOLATED VALIDATION BENCHMARK (SQLite3)
-- ==============================================================================

CREATE TABLE IF NOT EXISTS system_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT OR IGNORE INTO system_config (key, value) VALUES ('is_recording', '0');

CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    device_id TEXT,
    error_code INTEGER,
    daisy_active BOOLEAN,
    status TEXT,
    battery_v REAL,
    temperature_c REAL,
    humidity_pct REAL,
    pressure_inh2o REAL,
    timestamp_ms INTEGER
);

CREATE TABLE IF NOT EXISTS encoder_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telemetry_id INTEGER,
    channel_index INTEGER,
    displacement_in REAL,
    FOREIGN KEY (telemetry_id) REFERENCES telemetry(id) ON DELETE CASCADE
);