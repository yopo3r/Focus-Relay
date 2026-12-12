#!/bin/sh
# Instala Focus Relay (programa empaquetado) para el usuario actual: copia a ~/.local/opt y crea el acceso del menú.
# Sirve en cualquier distribución de Linux (no usa gestor de paquetes ni root) y es sh POSIX: no hace falta bash.
# Uso:  ./instalar.sh          (para quitar:  ./instalar.sh --quitar)
# Los mensajes siguen el idioma del sistema (es, en, fr, pt, de, it, nl, ru, ja, ko, zh); se puede forzar con FR_LANG=fr.
# shellcheck disable=SC1111
set -eu
# Idioma: FR_LANG, o el del sistema (LC_ALL / LC_MESSAGES / LANG); si no hay traducción, inglés.
LANG_CODE="${FR_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}}"
LANG_CODE=$(printf %s "$LANG_CODE" | cut -c1-2)
say() {
  case "$LANG_CODE:$1" in
    es:REMOVED) echo "Focus Relay quitado (tus datos en ~/.config/FocusRelayDesktop se conservan)." ;;
    fr:REMOVED) echo "Focus Relay supprimé (vos données dans ~/.config/FocusRelayDesktop sont conservées)." ;;
    pt:REMOVED) echo "Focus Relay removido (seus dados em ~/.config/FocusRelayDesktop foram mantidos)." ;;
    de:REMOVED) echo "Focus Relay entfernt (deine Daten in ~/.config/FocusRelayDesktop bleiben erhalten)." ;;
    it:REMOVED) echo "Focus Relay rimosso (i tuoi dati in ~/.config/FocusRelayDesktop vengono conservati)." ;;
    nl:REMOVED) echo "Focus Relay verwijderd (je gegevens in ~/.config/FocusRelayDesktop blijven bewaard)." ;;
    ru:REMOVED) echo "Focus Relay удалён (ваши данные в ~/.config/FocusRelayDesktop сохранены)." ;;
    ja:REMOVED) echo "Focus Relay を削除しました（~/.config/FocusRelayDesktop のデータは残ります）。" ;;
    ko:REMOVED) echo "Focus Relay를 제거했습니다(~/.config/FocusRelayDesktop의 데이터는 유지됩니다)." ;;
    zh:REMOVED) echo "已卸载 Focus Relay（~/.config/FocusRelayDesktop 中的数据已保留）。" ;;
    *:REMOVED) echo "Focus Relay removed (your data in ~/.config/FocusRelayDesktop is kept)." ;;
    es:DONE) echo "Listo: busca «Focus Relay» en el menú de aplicaciones." ;;
    fr:DONE) echo "Terminé : cherchez « Focus Relay » dans le menu des applications." ;;
    pt:DONE) echo "Pronto: procure «Focus Relay» no menu de aplicativos." ;;
    de:DONE) echo "Fertig: Suche „Focus Relay“ im Anwendungsmenü." ;;
    it:DONE) echo "Fatto: cerca «Focus Relay» nel menu delle applicazioni." ;;
    nl:DONE) echo "Klaar: zoek “Focus Relay” in het toepassingsmenu." ;;
    ru:DONE) echo "Готово: найдите «Focus Relay» в меню приложений." ;;
    ja:DONE) echo "完了：アプリケーションメニューで「Focus Relay」を探してください。" ;;
    ko:DONE) echo "완료: 응용 프로그램 메뉴에서 'Focus Relay'를 찾아보세요." ;;
    zh:DONE) echo "完成：请在应用程序菜单中查找“Focus Relay”。" ;;
    *:DONE) echo "Done: look for “Focus Relay” in the application menu." ;;
    es:NOTIF) echo "Para ver notificaciones se recomienda tener notify-send (paquete libnotify-bin en Debian/Ubuntu/Mint, libnotify en Fedora/Arch/Alpine/Void, libnotify-tools en openSUSE)." ;;
    fr:NOTIF) echo "Pour les notifications, notify-send est recommandé (paquet libnotify-bin sur Debian/Ubuntu/Mint, libnotify sur Fedora/Arch/Alpine/Void, libnotify-tools sur openSUSE)." ;;
    pt:NOTIF) echo "Para ver notificações, recomenda-se o notify-send (pacote libnotify-bin no Debian/Ubuntu/Mint, libnotify no Fedora/Arch/Alpine/Void, libnotify-tools no openSUSE)." ;;
    de:NOTIF) echo "Für Benachrichtigungen wird notify-send empfohlen (Paket libnotify-bin unter Debian/Ubuntu/Mint, libnotify unter Fedora/Arch/Alpine/Void, libnotify-tools unter openSUSE)." ;;
    it:NOTIF) echo "Per le notifiche si consiglia notify-send (pacchetto libnotify-bin su Debian/Ubuntu/Mint, libnotify su Fedora/Arch/Alpine/Void, libnotify-tools su openSUSE)." ;;
    nl:NOTIF) echo "Voor meldingen wordt notify-send aanbevolen (pakket libnotify-bin op Debian/Ubuntu/Mint, libnotify op Fedora/Arch/Alpine/Void, libnotify-tools op openSUSE)." ;;
    ru:NOTIF) echo "Для уведомлений рекомендуется notify-send (пакет libnotify-bin в Debian/Ubuntu/Mint, libnotify в Fedora/Arch/Alpine/Void, libnotify-tools в openSUSE)." ;;
    ja:NOTIF) echo "通知を表示するには notify-send を推奨します（パッケージ名：Debian/Ubuntu/Mint は libnotify-bin、Fedora/Arch/Alpine/Void は libnotify、openSUSE は libnotify-tools）。" ;;
    ko:NOTIF) echo "알림을 보려면 notify-send를 권장합니다(패키지: Debian/Ubuntu/Mint는 libnotify-bin, Fedora/Arch/Alpine/Void는 libnotify, openSUSE는 libnotify-tools)." ;;
    zh:NOTIF) echo "建议安装 notify-send 以显示通知（软件包：Debian/Ubuntu/Mint 为 libnotify-bin，Fedora/Arch/Alpine/Void 为 libnotify，openSUSE 为 libnotify-tools）。" ;;
    *:NOTIF) echo "For notifications, notify-send is recommended (package libnotify-bin on Debian/Ubuntu/Mint, libnotify on Fedora/Arch/Alpine/Void, libnotify-tools on openSUSE)." ;;
  esac
}
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/opt/focus-relay"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
if [ "${1:-}" = "--quitar" ]; then
  rm -rf "$DEST" "$APPS/focus-relay.desktop" "$ICONS/focus-relay.png" "$HOME/.config/autostart/focus-relay-desktop.desktop"
  say REMOVED; exit 0
fi
mkdir -p "$DEST" "$APPS" "$ICONS"
cp -a "$SRC"/. "$DEST"/
cp "$SRC/focus-relay.png" "$ICONS/focus-relay.png"
cat > "$APPS/focus-relay.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Focus Relay
Comment=Temporizador de estudio
Exec="$DEST/FocusRelay"
Icon=focus-relay
Terminal=false
Categories=Utility;Education;
StartupWMClass=FocusRelay
DESK
chmod +x "$APPS/focus-relay.desktop" "$DEST/FocusRelay"
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$APPS" || true; fi
say DONE
if ! command -v notify-send >/dev/null 2>&1; then say NOTIF; fi
