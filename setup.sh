#!/bin/bash
# FlowCRM Setup Script
# Run as root: sudo bash setup.sh

set -e
echo "⚡ FlowCRM Setup Starting..."

# Create app directory
mkdir -p /opt/flowcrm
cp app.py /opt/flowcrm/
cp index.html /opt/flowcrm/
cp requirements.txt /opt/flowcrm/

# Install Python venv
apt-get install -y python3-venv python3-pip 2>/dev/null || true

# Create virtual environment
cd /opt/flowcrm
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install flask

# Set permissions
chown -R www-data:www-data /opt/flowcrm

# Install systemd service
cp flowcrm.service /etc/systemd/system/flowcrm.service
systemctl daemon-reload
systemctl enable flowcrm
systemctl restart flowcrm

sleep 2
systemctl status flowcrm --no-pager

IP=$(hostname -I | awk '{print $1}')
echo ""
echo "✅ FlowCRM is running!"
echo "🌐 URL: http://${IP}:8090"
echo "🔑 Password: admin123"
echo ""
echo "Commands:"
echo "  systemctl status flowcrm   — Check status"
echo "  systemctl restart flowcrm  — Restart"
echo "  journalctl -u flowcrm -f   — View logs"
echo ""
echo "⚠️  CHANGE THE PASSWORD in app.py (line: PASSWORD = 'admin123')"
