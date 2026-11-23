#!/usr/bin/env bash
# Встановлення Nebula Games у ~/.local
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS="$DATA/applications"
DEST="$DATA/nebula-games"
BIN="$HOME/.local/bin"
ICONS="$DATA/icons"

echo "-> Встановлення в $DEST..."
mkdir -p "$DEST" "$APPS" "$BIN" "$ICONS" "$ICONS/hicolor/scalable/apps" "$ICONS/hicolor/512x512/apps"

install -m 755 "$SRC/app.py" "$DEST/app.py"
install -m 644 "$SRC/stg.py" "$DEST/stg.py"
install -m 644 "$SRC/vf.py" "$DEST/vf.py"
install -m 644 "$SRC/README.md" "$DEST/README.md" 2>/dev/null || true

# Встановлення іконок
if [ -f "$SRC/assets/nebula-games.svg" ]; then
    install -m 644 "$SRC/assets/nebula-games.svg" "$ICONS/nebula-games.svg"
    install -m 644 "$SRC/assets/nebula-games.svg" "$ICONS/hicolor/scalable/apps/nebula-games.svg"
fi
if [ -f "$SRC/assets/nebula-games.png" ]; then
    install -m 644 "$SRC/assets/nebula-games.png" "$ICONS/nebula-games.png"
    install -m 644 "$SRC/assets/nebula-games.png" "$ICONS/hicolor/512x512/apps/nebula-games.png"
fi

# Створення симлінка для швидкого виклику
ln -sf "$DEST/app.py" "$BIN/nebula-games"

# Налаштування .desktop файлу
sed "s|@DEST@|$DEST|g" "$SRC/nebula-games.desktop" > "$APPS/nebula-games.desktop"
update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -f -t "$ICONS/hicolor" 2>/dev/null || true

# Перевірка залежностей
python3 - <<'PY'
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
print("-> gtk4 / libadwaita: OK")
PY

echo
echo "Готово!"
echo "  Запуск із консолі:   nebula-games"
echo "  У меню додатків:     Nebula Games"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "  ! $BIN відсутній у PATH. Додайте: export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac
