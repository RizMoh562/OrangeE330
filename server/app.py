import csv
import io
import sqlite3
import subprocess
from flask import Flask, Response, jsonify, render_template, request

app = Flask(__name__)
DB_PATH = "datalogger.db"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_default_config():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('is_recording', '0');"
            )
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('active_session_id', '0');"
            )
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('sample_rate_ms', '1000');"
            )
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('zero_trigger', '0');"
            )
            conn.commit()
    except Exception as e:
        print(f"[INIT CONFIG ERROR]: {e}")


init_default_config()


def check_service_status(service_name):
    try:
        result = subprocess.run(
            ["systemctl", "is-active", service_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=2,
        )
        return result.stdout.strip() == "active"
    except Exception:
        return False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status", methods=["GET"])
def get_status():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT value FROM system_config WHERE key = 'is_recording';"
            )
            rec_row = cursor.fetchone()
            is_recording = rec_row["value"] == "1" if rec_row else False

            cursor.execute(
                "SELECT value FROM system_config WHERE key = 'active_session_id';"
            )
            session_row = cursor.fetchone()
            active_session_id = (
                int(session_row["value"])
                if session_row and session_row["value"].isdigit()
                else 0
            )

            cursor.execute(
                "SELECT value FROM system_config WHERE key = 'sample_rate_ms';"
            )
            rate_row = cursor.fetchone()
            sample_rate_ms = (
                int(rate_row["value"])
                if rate_row and rate_row["value"].isdigit()
                else 1000
            )

            cursor.execute("SELECT MAX(id) as last_id FROM test_sessions;")
            last_sess_row = cursor.fetchone()
            last_session_id = (
                last_sess_row["last_id"]
                if last_sess_row and last_sess_row["last_id"]
                else 0
            )

            cursor.execute(
                "SELECT *, strftime('%s', 'now') - strftime('%s', recorded_at) AS last_seen_sec FROM telemetry ORDER BY id DESC LIMIT 1;"
            )
            last_telemetry = cursor.fetchone()
            last_sample = dict(last_telemetry) if last_telemetry else None

            last_seen_sec = (
                int(last_sample["last_seen_sec"])
                if last_sample and last_sample.get("last_seen_sec") is not None
                else 9999
            )
            uart_active = last_seen_sec <= 3

            if last_sample:
                cursor.execute(
                    """
                    SELECT displacement_in FROM encoder_channels 
                    WHERE telemetry_id = ? ORDER BY channel_index ASC;
                """,
                    (last_sample["id"],),
                )
                encoder_rows = cursor.fetchall()
                last_sample["encoders"] = [
                    row["displacement_in"] for row in encoder_rows
                ]

            services_health = {
                "ingest_service": check_service_status(
                    "datalogger_ingest.service"
                ),
                "api_service": check_service_status("datalogger_api.service"),
            }

            return jsonify(
                {
                    "is_recording": is_recording,
                    "active_session_id": active_session_id,
                    "last_session_id": last_session_id,
                    "sample_rate_ms": sample_rate_ms,
                    "uart_active": uart_active,
                    "last_seen_sec": last_seen_sec,
                    "services_health": services_health,
                    "last_sample": last_sample,
                }
            )
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/config/sample_rate", methods=["POST"])
def set_sample_rate():
    try:
        data = request.get_json() or {}
        rate_ms = int(data.get("rate_ms", 1000))
        if rate_ms < 100 or rate_ms > 5000:
            return jsonify(
                {
                    "status": "error",
                    "message": "Invalid rate (100ms - 5000ms)",
                }
            ), 400

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('sample_rate_ms', ?);",
                (str(rate_ms),),
            )
            conn.commit()

        return jsonify(
            {
                "status": "success",
                "message": f"Sample rate set to {rate_ms} ms.",
            }
        )
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/sensors/zero", methods=["POST"])
def zero_sensors_web():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('zero_trigger', '1');"
            )
            conn.commit()
        return jsonify(
            {"status": "success", "message": "Zero trigger activated."}
        )
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/session/start", methods=["POST"])
def start_session():
    try:
        data = request.get_json() or {}
        test_number = data.get("test_number", "TEST-01")
        client_name = data.get("client_name", "Acme Testing Corp")
        job_number = data.get("job_number", "JOB-2026-001")
        specimen_number = data.get("specimen_number", "SPEC-01")
        job_address = data.get("job_address", "N/A")
        design_limit_in = float(data.get("design_limit_in", 0.500))
        rate_ms = int(data.get("rate_ms", 200))

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO test_sessions (
                    test_number, client_name, job_number, specimen_number, job_address, design_limit_in, status
                ) VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE');
            """,
                (
                    test_number,
                    client_name,
                    job_number,
                    specimen_number,
                    job_address,
                    design_limit_in,
                ),
            )
            new_session_id = cursor.lastrowid
            cursor.execute(
                "UPDATE system_config SET value = '1' WHERE key = 'is_recording';"
            )
            cursor.execute(
                "UPDATE system_config SET value = ? WHERE key = 'active_session_id';",
                (str(new_session_id),),
            )
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('sample_rate_ms', ?);",
                (str(rate_ms),),
            )
            conn.commit()

        return jsonify(
            {
                "status": "success",
                "message": f"Test #{test_number} started.",
                "session_id": new_session_id,
            }
        )
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/session/stop", methods=["POST"])
def stop_session():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT value FROM system_config WHERE key = 'active_session_id';"
            )
            session_row = cursor.fetchone()
            active_id = session_row["value"] if session_row else "0"

            if active_id != "0":
                cursor.execute(
                    "UPDATE test_sessions SET status = 'COMPLETED' WHERE id = ?;",
                    (active_id,),
                )

            cursor.execute(
                "UPDATE system_config SET value = '0' WHERE key = 'is_recording';"
            )
            cursor.execute(
                "UPDATE system_config SET value = '0' WHERE key = 'active_session_id';"
            )
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('sample_rate_ms', '1000');"
            )
            conn.commit()

        return jsonify({"status": "success", "message": "Recording stopped."})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/system/restart", methods=["POST"])
def restart_services():
    try:
        subprocess.Popen(
            [
                "sudo",
                "systemctl",
                "restart",
                "datalogger_ingest.service",
                "datalogger_api.service",
            ]
        )
        return jsonify({"status": "success", "message": "Services restarted."})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/export/csv/<int:session_id>", methods=["GET"])
def export_csv(session_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM test_sessions WHERE id = ?;", (session_id,)
            )
            session = cursor.fetchone()
            if not session:
                return jsonify({"error": "Session not found"}), 404

            cursor.execute(
                "SELECT * FROM telemetry WHERE session_id = ? ORDER BY id ASC;",
                (session_id,),
            )
            telemetry_rows = cursor.fetchall()

            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(["=========================================="])
            writer.writerow(["ASTM E330 STRUCTURAL TESTING REPORT"])
            writer.writerow(["=========================================="])
            writer.writerow(["Test Number:", session["test_number"]])
            writer.writerow(["Client Name:", session["client_name"]])
            writer.writerow(["Job Number:", session["job_number"]])
            writer.writerow(["Specimen Number:", session["specimen_number"]])
            writer.writerow(["Job Address:", session["job_address"]])
            writer.writerow(
                ["Design Criteria Limit (in):", session["design_limit_in"]]
            )
            writer.writerow(["Test Date:", session["created_at"]])
            writer.writerow(["=========================================="])
            writer.writerow([])

            cursor.execute(
                """
                SELECT MAX(channel_index) as max_ch FROM encoder_channels 
                WHERE telemetry_id IN (SELECT id FROM telemetry WHERE session_id = ?);
            """,
                (session_id,),
            )
            max_ch_row = cursor.fetchone()
            total_channels = (
                (max_ch_row["max_ch"] + 1)
                if max_ch_row and max_ch_row["max_ch"] is not None
                else 12
            )

            headers = [
                "Timestamp_ms",
                "Diff_Pressure_inH2O",
                "Baro_Pressure_hPa",
                "Battery_V",
                "Temp_C",
                "RH_pct",
            ]
            for i in range(total_channels):
                headers.append(f"Ch{i}_Deflection_in")
            writer.writerow(headers)

            for row in telemetry_rows:
                cursor.execute(
                    """
                    SELECT displacement_in FROM encoder_channels 
                    WHERE telemetry_id = ? ORDER BY channel_index ASC;
                """,
                    (row["id"],),
                )
                encoders = [
                    (
                        enc["displacement_in"]
                        if enc["displacement_in"] is not None
                        else "NC"
                    )
                    for enc in cursor.fetchall()
                ]
                data_row = [
                    row["timestamp_ms"],
                    row["pressure_inh2o"],
                    row["baro_pressure_hpa"],
                    row["battery_v"],
                    row["temperature_c"],
                    row["humidity_pct"],
                ] + encoders
                writer.writerow(data_row)

            filename = f"ASTM_Report_{session['test_number']}_Session_{session_id}.csv"
            return Response(
                output.getvalue(),
                mimetype="text/csv",
                headers={
                    "Content-Disposition": f"attachment; filename={filename}"
                },
            )
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)