==============================================
  Telegram MP3 Music Bot - VPS Setup Guide
==============================================

REQUIREMENTS:
  - Python 3.10+
  - ffmpeg
  - pip packages (see requirements.txt)

INSTALLATION STEPS:

1. Install system dependencies:
   Ubuntu/Debian:
     sudo apt update && sudo apt install -y python3 python3-pip ffmpeg

   CentOS/RHEL:
     sudo yum install -y python3 python3-pip ffmpeg

2. Install Python packages:
     pip3 install -r requirements.txt

3. Setup config:
     cp .env.example .env
     nano .env     # Fill in your API_ID, API_HASH, BOT_TOKEN

4. (Optional) Add cookies.txt for age-restricted videos:
     Place your cookies.txt (Netscape format) in the same folder.

5. Run the bot:
     python3 main.py

6. Run as background service (recommended):

   --- Using screen ---
     screen -S mp3bot
     python3 main.py
     Ctrl+A then D  (detach)

   --- Using systemd ---
   Create file: /etc/systemd/system/mp3bot.service

     [Unit]
     Description=Telegram MP3 Music Bot
     After=network.target

     [Service]
     Type=simple
     WorkingDirectory=/path/to/your/bot/folder
     ExecStart=/usr/bin/python3 main.py
     Restart=always
     RestartSec=10

     [Install]
     WantedBy=multi-user.target

   Then run:
     sudo systemctl daemon-reload
     sudo systemctl enable mp3bot
     sudo systemctl start mp3bot
     sudo systemctl status mp3bot

COMMANDS:
  /start                    - Welcome message
  /help                     - Usage guide
  /ping                     - Bot latency, uptime, CPU/RAM/Disk stats
  /song <YouTube URL>       - Download by link
  /song <Song Name>         - Search and download

==============================================
