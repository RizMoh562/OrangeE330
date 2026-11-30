#!/bin/bash
set -e

echo "========================================================"
echo " ASTM E330 DATALOGGER AUTOMATED SETUP (STATELESS MASTER)"
echo "========================================================"

# [1/6] Install System Dependencies
echo "[1/6] Installing Linux packages..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-pip python3-venv sqlite3 nginx systemd git network-manager dnsmasq

# [2/6] Configure Serial Permissions & Enable UART5 Hardware Overlay
echo "[2/6] Configuring Serial Permissions (dialout) and UART5 Overlay..."

sudo usermod -aG dialout root
sudo usermod -aG dialout orangepi 2>/dev/null || true
sudo usermod -aG dialout $USER 2>/dev/null || true

ENV_FILE=""
if [ -f /boot/orangepiEnv.txt ]; then
    ENV_FILE="/boot/orangepiEnv.txt"
elif [ -f /boot/armbianEnv.txt ]; then
    ENV_FILE="/boot/armbianEnv.txt"
elif [ -f /boot/Env.txt ]; then
    ENV_FILE="/boot/Env.txt"
elif [ -f /boot/boardEnv.txt ]; then
    ENV_FILE="/boot/boardEnv.txt"
fi

if [ -n "$ENV_FILE" ]; then
    if grep -q "^overlays=" "$ENV_FILE"; then
        if ! grep -q "uart5" "$ENV_FILE"; then
            sudo sed -i '/^overlays=/ s/$/ uart5/' "$ENV_FILE"
            echo "[INFO]: Appended uart5 overlay to $ENV_FILE"
        fi
    else
        echo "overlays=uart5" | sudo tee -a "$ENV_FILE"
        echo "[INFO]: Created overlays entry with uart5 in $ENV_FILE"
    fi
else
    echo "[WARN]: Could not automatically locate /boot env file. Verify kernel configuration."
fi

if [ -c /dev/ttyS5 ]; then
    sudo chmod 666 /dev/ttyS5
fi

# [3/6] Set up Python Virtual Environment
echo "[3/6] Setting up Python virtual environment..."
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
SERVER_DIR="$SCRIPT_DIR/server"

cd "$SERVER_DIR"
if [ ! -d "virtu" ]; then
    python3 -m venv virtu
fi

./virtu/bin/pip install --upgrade pip
./virtu/bin/pip install flask gunicorn pyserial

# [4/6] Initialize SQLite Database
echo "[4/6] Initializing SQLite database schema..."
if [ ! -f "datalogger.db" ]; then
    sqlite3 datalogger.db < schema.sql
fi

# [5/6] Register Systemd Services & Configure Nginx Proxy
echo "[5/6] Registering Systemd Services and Nginx Configuration..."

cat << EOF | sudo tee /etc/systemd/system/datalogger_ingest.service > /dev/null
[Unit]
Description=ASTM E330 Datalogger UART Ingestion Service
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$SERVER_DIR
ExecStartPre=/bin/sh -c 'chmod 666 /dev/ttyS5 2>/dev/null || true'
ExecStart=$SERVER_DIR/virtu/bin/python3 uart_ingest.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

cat << EOF | sudo tee /etc/systemd/system/datalogger_api.service > /dev/null
[Unit]
Description=ASTM E330 Datalogger Flask Web API
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$SERVER_DIR
ExecStart=$SERVER_DIR/virtu/bin/gunicorn --bind 127.0.0.1:5000 app:app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

sudo rm -f /etc/nginx/sites-enabled/default
if [ -f "$SERVER_DIR/nginx_datalogger.conf" ]; then
    sudo cp "$SERVER_DIR/nginx_datalogger.conf" /etc/nginx/sites-available/datalogger
    sudo ln -sf /etc/nginx/sites-available/datalogger /etc/nginx/sites-enabled/datalogger
fi

sudo systemctl daemon-reload
sudo systemctl enable datalogger_ingest.service datalogger_api.service nginx

# ==============================================================================
# [6/6] WI-FI ACCESS POINT CONFIGURATION (COMMENTED FOR LOCAL / CLIENT SSID USE)
# ==============================================================================
# echo "[6/6] Setting up Wi-Fi Access Point (AP Mode)..."
# AP_SSID="ASTM_Datalogger_AP"
# AP_PASS="ASTM123456"
#
# sudo nmcli connection delete "$AP_SSID" 2>/dev/null || true
# sudo nmcli connection add type wifi ifname wlan0 mode ap con-name "$AP_SSID" ssid "$AP_SSID"
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless.band bg
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless.channel 6
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless-security.key-mgmt wpa-psk
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless-security.proto rsn
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless-security.pairwise ccmp
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless-security.group ccmp
# sudo nmcli connection modify "$AP_SSID" 802-11-wireless-security.psk "$AP_PASS"
# sudo nmcli connection modify "$AP_SSID" ipv4.method shared
# sudo nmcli connection modify "$AP_SSID" connection.autoconnect yes
# sudo nmcli connection up "$AP_SSID" 2>/dev/null || true

sudo systemctl restart datalogger_ingest.service datalogger_api.service nginx

echo "========================================================"
echo " Setup Completed Successfully!"
echo " UART5 permissions and services configured."
echo "========================================================"