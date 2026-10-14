#!/bin/bash
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PLIST_NAME="com.pikmi.bot.plist"
TARGET_DIR="$HOME/Library/LaunchAgents"
TARGET_PLIST="$TARGET_DIR/$PLIST_NAME"

echo "⚙️ Настройка автозапуска бота на macOS (LaunchAgent)..."

mkdir -p "$TARGET_DIR"

# Остановка предыдущей версии службы, если была загружена
if launchctl list 2>/dev/null | grep -q "com.pikmi.bot"; then
    echo "Остановка предыдущей версии службы..."
    launchctl unload "$TARGET_PLIST" 2>/dev/null || true
fi

# Копируем plist файл
cp "$DIR/$PLIST_NAME" "$TARGET_PLIST"

# Загружаем и запускаем службу
launchctl load -w "$TARGET_PLIST"

echo ""
echo "✅ Бот успешно установлен в автозапуск macOS и запущен в фоновом режиме!"
echo "Теперь бот работает сам: он запускается вместе с системой и работает без открытого терминала."
echo ""
echo "• Проверить статус: ./status_bot.sh"
echo "• Посмотреть логи: tail -f bot.log"
echo "• Отключить автозапуск: ./uninstall_autostart.sh"

