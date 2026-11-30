"""
==============================================================================
TEST SCRIPT: INGESTION DAEMON TO ISOLATED TEST DATABASE
Description: Parses UART JSON and writes to datalogger_test.db for verification.
==============================================================================
"""

import json
import sqlite3
import time
import serial

SERIAL_PORT = "/dev/ttyS0"
BAUD_RATE = 115200
DB_PATH = "datalogger_test.db"


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def main():
    print(f"[TEST INGEST]: Starting test daemon on {SERIAL_PORT}...")
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        ser.reset_input_buffer()
    except Exception as e:
        print(f"[ERROR]: Could not open serial port: {e}")
        return

    while True:
        try:
            if ser.in_waiting > 0:
                line = (
                    ser.readline().decode("utf-8", errors="replace").strip()
                )

                if (
                    not line
                    or not line.startswith("{")
                    or not line.endswith("}")
                ):
                    continue

                data = json.loads(line)

                with get_db() as conn:
                    cursor = conn.cursor()
                    cursor.execute(
                        "SELECT value FROM system_config WHERE key = 'is_recording';"
                    )
                    row = cursor.fetchone()
                    is_recording = row["value"] == "1" if row else False

                    if is_recording:
                        cursor.execute(
                            """
                            INSERT INTO telemetry (
                                device_id, error_code, daisy_active, status, 
                                battery_v, temperature_c, humidity_pct, pressure_inh2o, timestamp_ms
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                            (
                                data.get("id"),
                                data.get("err"),
                                1 if data.get("dsy") else 0,
                                data.get("st"),
                                float(data.get("bat", 0)),
                                float(data.get("temp", 0)),
                                float(data.get("rh", 0)),
                                float(data.get("press", 0)),
                                int(data.get("t_ms", 0)),
                            ),
                        )

                        telemetry_id = cursor.lastrowid

                        draw_wires = data.get("dw", [])
                        for idx, val in enumerate(draw_wires):
                            cursor.execute(
                                """
                                INSERT INTO encoder_channels (telemetry_id, channel_index, displacement_in)
                                VALUES (?, ?, ?);
                            """,
                                (telemetry_id, idx, float(val)),
                            )

                        conn.commit()
                        print(
                            f"[DB SAVE]: Saved row ID #{telemetry_id} | Press: {data.get('press')} inH2O"
                        )
                    else:
                        print(
                            f"[STANDBY]: Live UART -> Press: {data.get('press')} inH2O | Bat: {data.get('bat')} V"
                        )

            else:
                time.sleep(0.05)

        except json.JSONDecodeError:
            print("[WARN]: Corrupted JSON frame.")
        except KeyboardInterrupt:
            print("[STOP]: Ingestion stopped.")
            break
        except Exception as e:
            print(f"[ERROR]: Unexpected error: {e}")
            time.sleep(1)

    ser.close()


if __name__ == "__main__":
    main()