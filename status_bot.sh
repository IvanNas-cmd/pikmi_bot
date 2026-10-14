#!/bin/bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$DIR/bot.pid"
LOG_FILE="$DIR/bot.log"

echo "🔍 Проверка статуса бота..."

RUNNING=false

# Check LaunchAgent
if launchctl list 2>/dev/null | grep -q "com.pikmi.bot"; then
    echo "🟢 Автозапуск macOS (LaunchAgent): АКТИВЕН"
    RUNNING=true
fi

# Check PID file
if [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null; then
    echo "🟢 Фоновый процесс (PID: $(cat "$PID_FILE")): РАБОТАЕТ"
    RUNNING=true
fi

# Check general process
PIDS=$(pgrep -f "pikmi_bot/main.py" || true)
if [ -n "$PIDS" ] && [ "$RUNNING" = false ]; then
    echo "🟢 Процесс python main.py ($PIDS): РАБОТАЕТ"
    RUNNING=true
fi

if [ "$RUNNING" = false ]; then
    echo "🔴 Бот в данный момент НЕ запущен."
fi

echo ""
echo "📋 Последние строки из лога ($LOG_FILE):"
if [ -f "$LOG_FILE" ]; then
    tail -n 10 "$LOG_FILE"
else
    echo "(файл логов пока пуст)"
fi

