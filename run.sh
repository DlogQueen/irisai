#!/bin/bash

# Iris AI Web Server Startup Script

echo "💜 Starting Iris AI Web Server..."

# Check if virtual environment exists, create if not
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

# Install beautifulsoup4 (required for web scraping)
pip install beautifulsoup4

# Create uploads directory if it doesn't exist
mkdir -p uploads

# Set environment variables
export FLASK_APP=main.py
export FLASK_ENV=production

# Get local IP address for external access
LOCAL_IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
echo "Local access: http://localhost:5001"
echo "Network access: http://${LOCAL_IP}:5001"

# Run the server
echo "💜 Iris is now online!"
python main.py

