"""
==============================================================================
TEST SCRIPT: DIRECT UART MONO-THREAD READ
Description: Verifies raw incoming serial frames on /dev/ttyS0 @ 115200 baud
             and displays parsed JSON fields in console.
==============================================================================
"""

import json
import time
import serial

SERIAL_PORT = "/dev/ttyS0"
BAUD_RATE = 115200


def main():
    print(f"[TEST]: Listening for raw UART data on {SERIAL_PORT}...")
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        ser.reset_input_buffer()
    except Exception as e:
        print(f"[ERROR]: Failed to open serial port: {e}")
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
                print(f"[RAW FRAME]: {line}")
                print(
                    f" -> ID: {data.get('id')} | Press: {data.get('press')} inH2O | Bat: {data.get('bat')} V | Temp: {data.get('temp')} °C\n"
                )
            else:
                time.sleep(0.05)

        except json.JSONDecodeError:
            print("[WARN]: Incomplete or corrupted JSON frame received.")
        except KeyboardInterrupt:
            print("[STOP]: Terminating UART listener.")
            break
        except Exception as e:
            print(f"[ERROR]: Unexpected serial error: {e}")
            time.sleep(1)

    ser.close()


if __name__ == "__main__":
    main()