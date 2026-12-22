#!/data/data/com.termux/files/usr/bin/bash
# Runs on the old Android phone in Termux. The phone only listens: it streams its
# microphone (16 kHz mono s16le PCM) to the PC, which transcribes and decides.
#
# One-time setup in Termux:
#   pkg install pulseaudio netcat-openbsd
#   Android settings > Apps > Termux > Permissions: allow the microphone
# Usage:
#   JARVIS_PC=192.168.0.10 JARVIS_TOKEN=<VOICE_PHONE_TOKEN> ./stream-mic.sh
set -euo pipefail

: "${JARVIS_PC:?set JARVIS_PC to the PC address on the home network}"
: "${JARVIS_TOKEN:?set JARVIS_TOKEN to the PC's VOICE_PHONE_TOKEN}"
port="${JARVIS_PORT:-8765}"

pulseaudio --check 2>/dev/null || pulseaudio --start --load="module-sles-source" --exit-idle-time=-1

# Reconnects forever: Wi-Fi drops and PC restarts must not need a hand on the phone.
while true; do
  { printf '%s\n' "$JARVIS_TOKEN"; parec --rate=16000 --channels=1 --format=s16le; } \
    | nc "$JARVIS_PC" "$port" || true
  sleep 3
done
