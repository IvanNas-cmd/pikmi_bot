#!/bin/bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$DIR/bot.pid"

STOPPED=false

# 1. Check PID file
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "🛑 Остановка бота по PID ($PID)..."
        kill "$PID" 2>/dev/null || true
        rm -f "$PID_FILE"
        STOPPED=true
    else
        rm -f "$PID_FILE"
    fi
fi

# 2. Check LaunchAgent
if launchctl list 2>/dev/null | grep -q "com.pikmi.bot"; then
    echo "🛑 Отключение службы launchctl..."
    launchctl unload "$HOME/Library/LaunchAgents/com.pikmi.bot.plist" 2>/dev/null || true
    STOPPED=true
fi

# 3. Fallback: check pgrep for any running main.py in pikmi_bot
PIDS=$(pgrep -f "pikmi_bot/main.py" || true)
if [ -n "$PIDS" ]; then
    echo "🛑 Остановка оставшихся процессов бота ($PIDS)..."
    kill $PIDS 2>/dev/null || true
    STOPPED=true
fi

if [ "$STOPPED" = true ]; then
    echo "✅ Бот успешно остановлен."
else
    echo "Бот не был запущен."
fi

