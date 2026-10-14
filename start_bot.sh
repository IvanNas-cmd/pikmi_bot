#!/bin/bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$DIR/bot.pid"
LOG_FILE="$DIR/bot.log"

if [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null; then
    echo "⚠️ Бот уже запущен в фоновом режиме (PID: $(cat "$PID_FILE"))."
    exit 0
fi

echo "🚀 Запуск бота в фоновом режиме..."
nohup "$DIR/.venv/bin/python" "$DIR/main.py" >> "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"

sleep 1
if kill -0 $(cat "$PID_FILE") 2>/dev/null; then
    echo "✅ Бот успешно запущен в фоне (PID: $(cat "$PID_FILE"))!"
    echo "Терминал можно спокойно закрывать. Бот продолжит работать."
    echo ""
    echo "• Проверить статус: ./status_bot.sh"
    echo "• Посмотреть логи: tail -f bot.log"
    echo "• Остановить бота: ./stop_bot.sh"
else
    echo "❌ Ошибка при запуске бота. Проверьте bot.log:"
    tail -n 15 "$LOG_FILE"
fi

