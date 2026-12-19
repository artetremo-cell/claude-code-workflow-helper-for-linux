#!/bin/bash
# Legt den Starter im Menü und auf dem Schreibtisch an. Braucht kein Root.
#   ./install.sh [Ordner für neue Sessions] [--zentrale] [--autostart]
#     --zentrale    Zentrale fürs Handy gleich einschalten (geht auch später im Programm)
#     --autostart   Cockpit beim Anmelden starten
set -e
# t Deutsch Englisch
t() { case "${LC_ALL:-${LC_MESSAGES:-$LANG}}" in de*) echo "$1" ;; *) echo "$2" ;; esac; }
hier="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
zentrale="" autostart="" ordner="$HOME"
for a in "$@"; do
    case "$a" in
        --zentrale) zentrale=" --zentrale" ;;
        --autostart) autostart=1 ;;
        -*) t "Unbekannt: $a" "Unknown: $a"; exit 1 ;;
        *) ordner="$a" ;;
    esac
done
ordner="$(realpath -- "$ordner")"
[ -d "$ordner" ] || { t "Ordner gibt es nicht: $ordner" "Folder does not exist: $ordner"; exit 1; }
if ! python3 -c 'import gi
for n, v in (("Gtk", "3.0"), ("Vte", "2.91"), ("Notify", "0.7")): gi.require_version(n, v)' 2>/dev/null; then
    t "Es fehlen Pakete. Bitte zuerst:" "Some packages are missing. Please run first:"
    echo "  sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-notify-0.7"
    exit 1
fi
command -v claude >/dev/null || [ -x "$HOME/.local/bin/claude" ] || t "Hinweis: Claude Code ist noch nicht installiert." "Note: Claude Code is not installed yet."
menue="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$menue"
starter="$menue/claude-cockpit.desktop"
cat > "$starter" <<EOF
[Desktop Entry]
Type=Application
Name=Claude-Cockpit
Comment=Claude Code in tabs, with accounts, macros and watcher
Comment[de]=Claude Code in Tabs, mit Konten, Makros und Wächter
Exec=/usr/bin/python3 "$hier/cockpit.py" --ordner "$ordner"$zentrale
Icon=$hier/icon.svg
Terminal=false
Categories=Development;
StartupWMClass=claude-cockpit
EOF
tisch="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
if [ -n "$tisch" ] && [ -d "$tisch" ] && [ "$tisch" != "$HOME" ]; then
    cp "$starter" "$tisch/Claude-Cockpit.desktop"
    chmod +x "$tisch/Claude-Cockpit.desktop"
    gio set "$tisch/Claude-Cockpit.desktop" metadata::trusted true 2>/dev/null || true
fi
auto="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/claude-cockpit.desktop"
if [ -n "$autostart" ]; then
    mkdir -p "$(dirname "$auto")"
    cp "$starter" "$auto"
    echo "X-GNOME-Autostart-Delay=10" >> "$auto"
else
    rm -f "$auto"
fi
t "Fertig. „Claude-Cockpit“ steht jetzt im Menü." "Done. Claude-Cockpit is now in your menu."
