#!/bin/bash
TARGET_PLIST="$HOME/Library/LaunchAgents/com.pikmi.bot.plist"

echo "🛑 Отключение автозапуска бота..."
if [ -f "$TARGET_PLIST" ]; then
    launchctl unload -w "$TARGET_PLIST" 2>/dev/null || true
    rm -f "$TARGET_PLIST"
    echo "✅ Служба автозапуска отключена и удалена из LaunchAgents."
else
    echo "Служба автозапуска не была найдена."
fi

