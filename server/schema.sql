PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS system_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT OR IGNORE INTO system_config (key, value) VALUES ('is_recording', '0');
INSERT OR IGNORE INTO system_config (key, value) VALUES ('active_session_id', '0');
INSERT OR IGNORE INTO system_config (key, value) VALUES ('sample_rate_sec', '1');

CREATE TABLE IF NOT EXISTS test_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    test_number TEXT DEFAULT 'TEST-01',
    client_name TEXT DEFAULT 'N/A',
    job_number TEXT DEFAULT 'N/A',
    specimen_number TEXT DEFAULT 'N/A',
    job_address TEXT DEFAULT 'N/A',
    design_limit_in REAL DEFAULT 0.0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'ACTIVE'
);

CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    device_id TEXT,
    error_code INTEGER,
    daisy_active BOOLEAN,
    status TEXT,
    battery_v REAL,
    temperature_c REAL,
    humidity_pct REAL,
    pressure_inh2o REAL,
    baro_pressure_hpa REAL,
    timestamp_ms INTEGER,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES test_sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS encoder_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telemetry_id INTEGER,
    channel_index INTEGER,
    displacement_in REAL,
    FOREIGN KEY (telemetry_id) REFERENCES telemetry(id) ON DELETE CASCADE
);