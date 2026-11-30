import json
import os
import sqlite3
import time
import serial

SERIAL_PORT = "/dev/ttyS5"
BAUD_RATE = 115200

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "datalogger.db")

prev_hw_btn_trig = False
prev_hw_btn_zero = False

# Variables de Offset para Tara
pressure_offset = 0.0
encoder_offsets = {}


def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def calculate_checksum(data_str):
    checksum = 0
    for char in data_str:
        checksum ^= ord(char)
    return hex(checksum)[2:].upper()


def send_cmd_to_esp32(ser, cmd_dict):
    try:
        cmd_json = json.dumps(cmd_dict)
        ser.write((cmd_json + "\n").encode("utf-8"))
        print(f"[UART TX CMD]: {cmd_json}")
    except Exception as e:
        print(f"[UART TX ERROR]: {e}")


def process_uart_line(line, conn, ser):
    global prev_hw_btn_trig, prev_hw_btn_zero, pressure_offset, encoder_offsets

    try:
        if not line:
            return

        if "*" in line:
            json_payload, received_checksum = line.rsplit("*", 1)
            json_payload = json_payload.strip()
            received_checksum = received_checksum.strip().upper()
            if calculate_checksum(json_payload) != received_checksum:
                return
        else:
            json_payload = line.strip()

        data = json.loads(json_payload)
        cursor = conn.cursor()

        cursor.execute(
            "SELECT value FROM system_config WHERE key = 'is_recording';"
        )
        rec_row = cursor.fetchone()
        db_is_recording = (rec_row["value"] == "1") if rec_row else False

        cursor.execute(
            "SELECT value FROM system_config WHERE key = 'active_session_id';"
        )
        session_row = cursor.fetchone()
        active_session_id = (
            int(session_row["value"])
            if session_row and session_row["value"].isdigit()
            else 0
        )

        curr_hw_btn_trig = bool(data.get("btn_trig", False))
        curr_hw_btn_zero = bool(data.get("btn_zero", False))

        raw_press = float(data.get("press", 0.0))
        raw_dw = data.get("dw", [])
        daisy_active = bool(data.get("dsy", False))

        if daisy_active and len(raw_dw) < 24:
            raw_dw.extend([None] * (24 - len(raw_dw)))

        # 1. Botón Físico Único: TOGGLE START / STOP
        if curr_hw_btn_trig and not prev_hw_btn_trig:
            if not db_is_recording:
                cursor.execute(
                    "INSERT INTO test_sessions (test_number, client_name, job_number, specimen_number, status) VALUES ('HW-TEST', 'Physical Button', 'JOB-HW', 'SPEC-HW', 'ACTIVE');"
                )
                active_session_id = cursor.lastrowid
                cursor.execute(
                    "UPDATE system_config SET value = '1' WHERE key = 'is_recording';"
                )
                cursor.execute(
                    "UPDATE system_config SET value = ? WHERE key = 'active_session_id';",
                    (str(active_session_id),),
                )
                cursor.execute(
                    "INSERT OR REPLACE INTO system_config (key, value) VALUES ('sample_rate_ms', '200');"
                )
                conn.commit()
                db_is_recording = True
                send_cmd_to_esp32(ser, {"cmd": "set_rate", "rate_ms": 200})
                print(
                    f"[EVENT HW]: START Toggle Triggered -> Session #{active_session_id}"
                )
            else:
                if active_session_id > 0:
                    cursor.execute(
                        "UPDATE test_sessions SET status = 'COMPLETED' WHERE id = ?;",
                        (active_session_id,),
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
                db_is_recording = False
                send_cmd_to_esp32(ser, {"cmd": "set_rate", "rate_ms": 1000})
                print("[EVENT HW]: STOP Toggle Triggered -> Session Closed")

        # 2. Botón Físico TARA / ZERO
        if curr_hw_btn_zero and not prev_hw_btn_zero:
            pressure_offset = raw_press
            encoder_offsets.clear()
            for idx, val in enumerate(raw_dw):
                if val is not None:
                    encoder_offsets[idx] = float(val)
                else:
                    encoder_offsets[idx] = 0.0
            print("[EVENT HW]: TARE / ZERO Executed!")

        prev_hw_btn_trig = curr_hw_btn_trig
        prev_hw_btn_zero = curr_hw_btn_zero

        # 3. Revisar si se ordenó Tara desde la Web
        cursor.execute(
            "SELECT value FROM system_config WHERE key = 'zero_trigger';"
        )
        zero_row = cursor.fetchone()
        if zero_row and zero_row["value"] == "1":
            pressure_offset = raw_press
            encoder_offsets.clear()
            for idx, val in enumerate(raw_dw):
                if val is not None:
                    encoder_offsets[idx] = float(val)
                else:
                    encoder_offsets[idx] = 0.0
            cursor.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('zero_trigger', '0');"
            )
            conn.commit()
            print("[EVENT WEB]: TARE / ZERO Executed from UI!")

        # Aplicar Tara a los valores
        net_press = raw_press - pressure_offset
        net_dw = []
        for idx, val in enumerate(raw_dw):
            if val is not None:
                offset = encoder_offsets.get(idx, 0.0)
                net_dw.append(float(val) - offset)
            else:
                net_dw.append(None)

        current_status = (
            "RECORDING" if (db_is_recording and active_session_id > 0) else "STANDBY"
        )

        cursor.execute(
            """
            INSERT INTO telemetry (
                session_id, device_id, error_code, daisy_active, status, 
                battery_v, temperature_c, humidity_pct, pressure_inh2o, baro_pressure_hpa, timestamp_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
            (
                active_session_id if db_is_recording else 0,
                data.get("id", "UNKNOWN"),
                data.get("err", 0),
                1 if daisy_active else 0,
                current_status,
                float(data.get("bat", 0.0)),
                float(data.get("temp", 0.0)),
                float(data.get("rh", 0.0)),
                net_press,
                float(data.get("baro", 1013.25)),
                int(data.get("t_ms", 0)),
            ),
        )

        telemetry_id = cursor.lastrowid
        for idx, val in enumerate(net_dw):
            cursor.execute(
                """
                INSERT INTO encoder_channels (telemetry_id, channel_index, displacement_in)
                VALUES (?, ?, ?);
            """,
                (telemetry_id, idx, val),
            )

        conn.commit()

    except Exception as e:
        print(f"[UART PARSE ERROR]: {e}")


def main():
    print(
        f"[STARTUP]: Opening serial port {SERIAL_PORT} (UART5) @ {BAUD_RATE} baud..."
    )
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        ser.reset_input_buffer()
        print(f"[OK]: Connected to {SERIAL_PORT}")
    except Exception as e:
        print(f"[CRITICAL ERROR]: Could not open {SERIAL_PORT}: {e}")
        return

    conn = get_db_connection()
    last_rate_check = 0
    current_sample_rate = 1000

    while True:
        try:
            if time.time() - last_rate_check >= 1.5:
                last_rate_check = time.time()
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT value FROM system_config WHERE key = 'sample_rate_ms';"
                )
                row = cursor.fetchone()
                if row and row["value"].isdigit():
                    new_rate = int(row["value"])
                    if new_rate != current_sample_rate:
                        current_sample_rate = new_rate
                        send_cmd_to_esp32(ser, {"cmd": "set_rate", "rate_ms": new_rate})

            if ser.in_waiting > 0:
                line = ser.readline().decode("utf-8", errors="replace").strip()
                process_uart_line(line, conn, ser)
            else:
                time.sleep(0.01)

        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"[LOOP ERROR]: {e}")

    ser.close()
    conn.close()


if __name__ == "__main__":
    main()