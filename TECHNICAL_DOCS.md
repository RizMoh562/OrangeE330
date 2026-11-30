# ASTM E330 Structural Testing Datalogger - System Architecture & Technical Documentation

## Executive Overview
This repository contains the full backend, frontend, and deployment configurations for an industrial structural testing datalogger designed to perform tests under the **ASTM E330** standard. The system captures differential pressure and multi-channel linear displacement measurements using an **ESP32-S3** microcontroller, which streams telemetry data via UART to an **Orange Pi Zero 2W** Linux server running a high-performance Python application stack.

---

## 1. Hardware & Physical Interfaces
* **Hardware Units:** Orange Pi Zero 2W (Server / API) & ESP32-S3 (Sensor Acquisition).
* **Serial Telemetry Interface:** Hardware UART (`/dev/ttyS0` @ 115200 8N1).
* **Sensors Integrated:**
  * **Differential Pressure:** Honeywell HSCDRRN001PD2A3 (I2C address `0x28`).
  * **Linear Displacement Encoders:** Up to 12 CESI-1000P Draw Wire Encoders interfaced via LS7366R quadrature counters and MCP23017 SPI CS expansion.
  * **Environmental:** Temperature & Relative Humidity (I2C).
  * **System Monitoring:** Battery voltage via resistor divider on ESP32 ADC.

---

## 2. Software & Application Stack
* **Operating System:** Ubuntu 22.04 LTS on Orange Pi Zero 2W.
* **Programming Environment:** Python 3.10+ within an isolated virtual environment (`virtu/`).
* **Database Engine:** SQLite3 running with Write-Ahead Logging (`PRAGMA journal_mode=WAL;`) for high-throughput concurrent reads and writes.
* **WSGI & Web Server Stack:** Flask 3.0, Gunicorn (2 worker processes), and Nginx running as a Reverse Proxy on Port 80.
* **Process Management:** Linux `systemd` daemons managing UART ingestion and API availability.
* **Frontend Dashboard:** HTML5, Bootstrap 5 Dark Theme, Vanilla JavaScript, Chart.js.

---

## 3. Directory Structure
```text
OrangeE330/
├── .gitignore                  # Excludes databases, virtualenv, and compiled files
├── README.md                   # Quickstart guide and repository entry point
├── TECHNICAL_DOCS.md           # Developer & Software Architecture documentation
├── setup.sh                    # One-step automated deployment script
│
├── server/                     # Production Server Application
│   ├── app.py                  # Flask REST API and CSV export engine
│   ├── uart_ingest.py          # Asynchronous UART ingestion daemon (/dev/ttyS0)
│   ├── wsgi.py                 # Entry point for Gunicorn WSGI server
│   ├── schema.sql              # Relational SQLite database schema
│   ├── requirements.txt        # Python dependency manifest
│   ├── datalogger_ingest.service # Systemd daemon for UART ingestion
│   ├── datalogger_api.service    # Systemd daemon for Gunicorn/Flask
│   ├── nginx_datalogger.conf   # Nginx proxy reverse configuration (Port 80)
│   └── templates/
│       └── index.html          # Web dashboard UI with real-time Chart.js graphs
│
└── test/                       # Isolated Feature Testing & Benchmarks
    ├── dummy_uart_json.ino     # ESP32-S3 firmware simulator
    ├── uart.py                 # Low-level UART communication tester
    ├── schema_test.sql         # Simplified testing database schema
    ├── ingest_test.py          # Test ingestion script
    ├── app_test.py             # Minimalist Flask testing server
    └── templates/
        └── index_test.html     # Minimalist validation dashboard