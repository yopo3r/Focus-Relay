#!/bin/sh
# One-click installer for the source code / Instalador de un clic para el código fuente (Linux).
# Works on Debian/Ubuntu/Mint, Fedora/RHEL, Arch/Manjaro, openSUSE, Alpine and Void (any other distribution:
# it tells you what to install by hand). Installs what is needed, creates its own environment and adds
# "Focus Relay" to the application menu. Plain POSIX sh: no bash required.
#
#   ./install_linux.sh                  installs everything
#   ./install_linux.sh --no-packages    skips the system packages (you already have them / NixOS / no root)
#   ./install_linux.sh --packages-only  installs only the system packages and stops
#   PYTHON=python3.12 ./install_linux.sh   uses that interpreter (needs Python 3.9 or newer)
#   FR_PM=dnf ./install_linux.sh        forces the package manager (apt-get dnf yum pacman zypper apk xbps-install)
#   FR_DRY_RUN=1 ./install_linux.sh --packages-only    shows the package commands without running them
#
# Messages follow the system language (es, en, fr, pt, de, it, nl, ru, ja, ko, zh); force one with FR_LANG=fr.
# shellcheck disable=SC1111
set -eu
cd "$(dirname "$0")"
# Idioma: FR_LANG, o el del sistema (LC_ALL / LC_MESSAGES / LANG); si no hay traducción, inglés.
LANG_CODE="${FR_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}}"
LANG_CODE=$(printf %s "$LANG_CODE" | cut -c1-2)
say() {
  case "$LANG_CODE:$1" in
    es:SUDO) echo "Se pedirá tu contraseña para instalar paquetes del sistema (bandeja, notificaciones, ventanas)." ;;
    fr:SUDO) echo "Votre mot de passe sera demandé pour installer les paquets système (zone de notification, notifications, fenêtres)." ;;
    pt:SUDO) echo "Será pedida a sua senha para instalar pacotes do sistema (bandeja, notificações, janelas)." ;;
    de:SUDO) echo "Dein Passwort wird abgefragt, um Systempakete zu installieren (Tray, Benachrichtigungen, Fenster)." ;;
    it:SUDO) echo "Ti verrà chiesta la password per installare i pacchetti di sistema (area di notifica, notifiche, finestre)." ;;
    nl:SUDO) echo "Je wachtwoord wordt gevraagd om systeempakketten te installeren (systeemvak, meldingen, vensters)." ;;
    ru:SUDO) echo "Потребуется пароль для установки системных пакетов (трей, уведомления, окна)." ;;
    ja:SUDO) echo "システムパッケージ（トレイ、通知、ウィンドウ）をインストールするため、パスワードの入力が必要です。" ;;
    ko:SUDO) echo "시스템 패키지(트레이, 알림, 창)를 설치하려면 비밀번호가 필요합니다." ;;
    zh:SUDO) echo "安装系统组件（托盘、通知、窗口）需要输入您的密码。" ;;
    *:SUDO) echo "You will be asked for your password to install system packages (tray, notifications, windows)." ;;
    es:DEPS) echo "Instalando las dependencias de Python (puede tardar un minuto)…" ;;
    fr:DEPS) echo "Installation des dépendances Python (cela peut prendre une minute)…" ;;
    pt:DEPS) echo "Instalando as dependências do Python (pode levar um minuto)…" ;;
    de:DEPS) echo "Python-Abhängigkeiten werden installiert (das kann eine Minute dauern)…" ;;
    it:DEPS) echo "Installazione delle dipendenze Python (può richiedere un minuto)…" ;;
    nl:DEPS) echo "Python-afhankelijkheden worden geïnstalleerd (dit kan een minuut duren)…" ;;
    ru:DEPS) echo "Установка зависимостей Python (это может занять минуту)…" ;;
    ja:DEPS) echo "Python の依存パッケージをインストールしています（1分ほどかかります）…" ;;
    ko:DEPS) echo "Python 종속성을 설치하는 중입니다(1분 정도 걸릴 수 있습니다)…" ;;
    zh:DEPS) echo "正在安装 Python 依赖（可能需要一分钟）…" ;;
    *:DEPS) echo "Installing Python dependencies (this can take a minute)…" ;;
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
    es:NOPM) echo "No reconozco el gestor de paquetes de tu distribución, así que no se instalaron paquetes del sistema. Si las comprobaciones siguientes fallan, instala esto a mano y vuelve a ejecutar este script:" ;;
    fr:NOPM) echo "Gestionnaire de paquets non reconnu : aucun paquet système n'a été installé. Si les vérifications ci-dessous échouent, installez ceci à la main, puis relancez ce script :" ;;
    pt:NOPM) echo "Não reconheço o gerenciador de pacotes da sua distribuição, então nenhum pacote do sistema foi instalado. Se as verificações abaixo falharem, instale isto manualmente e execute este script de novo:" ;;
    de:NOPM) echo "Dein Paketmanager wurde nicht erkannt, daher wurden keine Systempakete installiert. Schlagen die folgenden Prüfungen fehl, installiere Folgendes von Hand und starte dieses Skript erneut:" ;;
    it:NOPM) echo "Gestore di pacchetti non riconosciuto: nessun pacchetto di sistema è stato installato. Se i controlli seguenti falliscono, installa questi pacchetti a mano e rilancia lo script:" ;;
    nl:NOPM) echo "Je pakketbeheerder is niet herkend, dus er zijn geen systeempakketten geïnstalleerd. Mislukken de controles hieronder, installeer dan het volgende handmatig en start dit script opnieuw:" ;;
    ru:NOPM) echo "Менеджер пакетов не распознан, поэтому системные пакеты не установлены. Если проверки ниже не пройдут, установите следующее вручную и запустите скрипт снова:" ;;
    ja:NOPM) echo "パッケージマネージャーを認識できなかったため、システムパッケージはインストールしていません。以下の確認に失敗した場合は、次を手動でインストールして、このスクリプトをもう一度実行してください：" ;;
    ko:NOPM) echo "패키지 관리자를 인식하지 못해 시스템 패키지를 설치하지 않았습니다. 아래 확인에 실패하면 다음을 직접 설치한 뒤 이 스크립트를 다시 실행하세요:" ;;
    zh:NOPM) echo "无法识别软件包管理器，因此未安装任何系统组件。如果下面的检查失败，请手动安装以下内容并重新运行此脚本：" ;;
    *:NOPM) echo "Could not recognise your package manager, so no system packages were installed. If the checks below fail, install these by hand and run this script again:" ;;
    es:NOROOT) echo "No se instalaron los paquetes del sistema: no eres root y no hay sudo ni doas. Si las comprobaciones siguientes fallan, instálalos como root (comando abajo) y vuelve a ejecutar este script:" ;;
    fr:NOROOT) echo "Les paquets système n'ont pas été installés : vous n'êtes pas root et ni sudo ni doas n'est disponible. Si les vérifications ci-dessous échouent, installez-les en root (commande ci-dessous), puis relancez ce script :" ;;
    pt:NOROOT) echo "Os pacotes do sistema não foram instalados: você não é root e não há sudo nem doas. Se as verificações abaixo falharem, instale-os como root (comando abaixo) e execute este script de novo:" ;;
    de:NOROOT) echo "Die Systempakete wurden nicht installiert: Du bist nicht root und weder sudo noch doas ist vorhanden. Schlagen die folgenden Prüfungen fehl, installiere sie als root (Befehl unten) und starte dieses Skript erneut:" ;;
    it:NOROOT) echo "I pacchetti di sistema non sono stati installati: non sei root e non ci sono né sudo né doas. Se i controlli seguenti falliscono, installali come root (comando sotto) e rilancia lo script:" ;;
    nl:NOROOT) echo "De systeempakketten zijn niet geïnstalleerd: je bent geen root en er is geen sudo of doas. Mislukken de controles hieronder, installeer ze dan als root (opdracht hieronder) en start dit script opnieuw:" ;;
    ru:NOROOT) echo "Системные пакеты не установлены: вы не root, а sudo и doas отсутствуют. Если проверки ниже не пройдут, установите их от root (команда ниже) и запустите скрипт снова:" ;;
    ja:NOROOT) echo "システムパッケージはインストールしていません：root ではなく、sudo も doas もありません。以下の確認に失敗した場合は、root で次のコマンドを実行してから、このスクリプトをもう一度実行してください：" ;;
    ko:NOROOT) echo "시스템 패키지를 설치하지 않았습니다: root가 아니고 sudo와 doas도 없습니다. 아래 확인에 실패하면 root로 아래 명령을 실행한 뒤 이 스크립트를 다시 실행하세요:" ;;
    zh:NOROOT) echo "未安装系统组件：您不是 root，且没有 sudo 或 doas。如果下面的检查失败，请以 root 身份运行下面的命令，然后重新运行此脚本：" ;;
    *:NOROOT) echo "System packages were not installed: you are not root and neither sudo nor doas is available. If the checks below fail, install them as root (command below) and run this script again:" ;;
    es:NOPY) echo "Se necesita Python 3.9 o superior." ;;
    fr:NOPY) echo "Python 3.9 ou supérieur est requis." ;;
    pt:NOPY) echo "É necessário o Python 3.9 ou superior." ;;
    de:NOPY) echo "Python 3.9 oder neuer wird benötigt." ;;
    it:NOPY) echo "È necessario Python 3.9 o superiore." ;;
    nl:NOPY) echo "Python 3.9 of nieuwer is vereist." ;;
    ru:NOPY) echo "Требуется Python 3.9 или новее." ;;
    ja:NOPY) echo "Python 3.9 以上が必要です。" ;;
    ko:NOPY) echo "Python 3.9 이상이 필요합니다." ;;
    zh:NOPY) echo "需要 Python 3.9 或更高版本。" ;;
    *:NOPY) echo "Python 3.9 or newer is required." ;;
    es:NOTK) echo "Falta el módulo tkinter de Python. Instala el paquete de tu distribución (python3-tk, python3-tkinter o tk) y vuelve a ejecutar este script." ;;
    fr:NOTK) echo "Le module tkinter de Python est absent. Installez le paquet de votre distribution (python3-tk, python3-tkinter ou tk), puis relancez ce script." ;;
    pt:NOTK) echo "Falta o módulo tkinter do Python. Instale o pacote da sua distribuição (python3-tk, python3-tkinter ou tk) e execute este script de novo." ;;
    de:NOTK) echo "Das Python-Modul tkinter fehlt. Installiere das Paket deiner Distribution (python3-tk, python3-tkinter oder tk) und starte dieses Skript erneut." ;;
    it:NOTK) echo "Manca il modulo tkinter di Python. Installa il pacchetto della tua distribuzione (python3-tk, python3-tkinter o tk) e rilancia lo script." ;;
    nl:NOTK) echo "De Python-module tkinter ontbreekt. Installeer het pakket van je distributie (python3-tk, python3-tkinter of tk) en start dit script opnieuw." ;;
    ru:NOTK) echo "Отсутствует модуль tkinter для Python. Установите пакет вашего дистрибутива (python3-tk, python3-tkinter или tk) и запустите скрипт снова." ;;
    ja:NOTK) echo "Python の tkinter モジュールがありません。ディストリビューションのパッケージ（python3-tk、python3-tkinter または tk）をインストールして、このスクリプトをもう一度実行してください。" ;;
    ko:NOTK) echo "Python의 tkinter 모듈이 없습니다. 배포판의 패키지(python3-tk, python3-tkinter 또는 tk)를 설치한 뒤 이 스크립트를 다시 실행하세요." ;;
    zh:NOTK) echo "缺少 Python 的 tkinter 模块。请安装发行版提供的软件包（python3-tk、python3-tkinter 或 tk），然后重新运行此脚本。" ;;
    *:NOTK) echo "Python's tkinter module is missing. Install your distribution's package for it (python3-tk, python3-tkinter or tk) and run this script again." ;;
    es:NOVENV) echo "No se pudo crear el entorno virtual. Instala el paquete venv de Python de tu distribución (python3-venv en Debian/Ubuntu/Mint) y vuelve a ejecutar este script." ;;
    fr:NOVENV) echo "Impossible de créer l'environnement virtuel. Installez le paquet venv de Python de votre distribution (python3-venv sur Debian/Ubuntu/Mint), puis relancez ce script." ;;
    pt:NOVENV) echo "Não foi possível criar o ambiente virtual. Instale o pacote venv do Python da sua distribuição (python3-venv no Debian/Ubuntu/Mint) e execute este script de novo." ;;
    de:NOVENV) echo "Die virtuelle Umgebung konnte nicht erstellt werden. Installiere das venv-Paket von Python deiner Distribution (python3-venv unter Debian/Ubuntu/Mint) und starte dieses Skript erneut." ;;
    it:NOVENV) echo "Impossibile creare l'ambiente virtuale. Installa il pacchetto venv di Python della tua distribuzione (python3-venv su Debian/Ubuntu/Mint) e rilancia lo script." ;;
    nl:NOVENV) echo "De virtuele omgeving kon niet worden gemaakt. Installeer het venv-pakket van Python van je distributie (python3-venv op Debian/Ubuntu/Mint) en start dit script opnieuw." ;;
    ru:NOVENV) echo "Не удалось создать виртуальное окружение. Установите пакет venv для Python из вашего дистрибутива (python3-venv в Debian/Ubuntu/Mint) и запустите скрипт снова." ;;
    ja:NOVENV) echo "仮想環境を作成できませんでした。ディストリビューションの Python venv パッケージ（Debian/Ubuntu/Mint では python3-venv）をインストールして、このスクリプトをもう一度実行してください。" ;;
    ko:NOVENV) echo "가상 환경을 만들 수 없습니다. 배포판의 Python venv 패키지(Debian/Ubuntu/Mint에서는 python3-venv)를 설치한 뒤 이 스크립트를 다시 실행하세요." ;;
    zh:NOVENV) echo "无法创建虚拟环境。请安装发行版的 Python venv 软件包（Debian/Ubuntu/Mint 上为 python3-venv），然后重新运行此脚本。" ;;
    *:NOVENV) echo "Could not create the virtual environment. Install your distribution's Python venv package (python3-venv on Debian/Ubuntu/Mint) and run this script again." ;;
    es:PIPFAIL) echo "Falló la instalación de las dependencias de Python. Si el error menciona un compilador o cabeceras, instala las herramientas de compilación de tu distribución (gcc, python3-dev / python3-devel) y vuelve a ejecutar este script." ;;
    fr:PIPFAIL) echo "L'installation des dépendances Python a échoué. Si l'erreur mentionne un compilateur ou des en-têtes, installez les outils de compilation de votre distribution (gcc, python3-dev / python3-devel), puis relancez ce script." ;;
    pt:PIPFAIL) echo "A instalação das dependências do Python falhou. Se o erro mencionar um compilador ou cabeçalhos, instale as ferramentas de compilação da sua distribuição (gcc, python3-dev / python3-devel) e execute este script de novo." ;;
    de:PIPFAIL) echo "Die Installation der Python-Abhängigkeiten ist fehlgeschlagen. Nennt der Fehler einen Compiler oder Header, installiere die Build-Werkzeuge deiner Distribution (gcc, python3-dev / python3-devel) und starte dieses Skript erneut." ;;
    it:PIPFAIL) echo "Installazione delle dipendenze Python non riuscita. Se l'errore cita un compilatore o degli header, installa gli strumenti di compilazione della tua distribuzione (gcc, python3-dev / python3-devel) e rilancia lo script." ;;
    nl:PIPFAIL) echo "Het installeren van de Python-afhankelijkheden is mislukt. Noemt de fout een compiler of headers, installeer dan de buildtools van je distributie (gcc, python3-dev / python3-devel) en start dit script opnieuw." ;;
    ru:PIPFAIL) echo "Не удалось установить зависимости Python. Если в ошибке упоминаются компилятор или заголовочные файлы, установите средства сборки вашего дистрибутива (gcc, python3-dev / python3-devel) и запустите скрипт снова." ;;
    ja:PIPFAIL) echo "Python の依存パッケージのインストールに失敗しました。エラーにコンパイラやヘッダーの話が出ている場合は、ディストリビューションのビルドツール（gcc、python3-dev / python3-devel）をインストールして、このスクリプトをもう一度実行してください。" ;;
    ko:PIPFAIL) echo "Python 종속성 설치에 실패했습니다. 오류에 컴파일러나 헤더가 언급되면 배포판의 빌드 도구(gcc, python3-dev / python3-devel)를 설치한 뒤 이 스크립트를 다시 실행하세요." ;;
    zh:PIPFAIL) echo "安装 Python 依赖失败。如果错误提到编译器或头文件，请安装发行版的构建工具（gcc、python3-dev / python3-devel），然后重新运行此脚本。" ;;
    *:PIPFAIL) echo "Installing the Python dependencies failed. If the error mentions a compiler or headers, install your distribution's build tools (gcc, python3-dev / python3-devel) and run this script again." ;;
    es:OPTMISS) echo "Faltan algunas piezas opcionales (ícono de bandeja o notificaciones). Focus Relay funciona sin ellas; ejecuta «python3 main.py --diagnose» para ver qué falta." ;;
    fr:OPTMISS) echo "Certains éléments optionnels manquent (icône de la zone de notification ou notifications). Focus Relay fonctionne sans eux ; lancez « python3 main.py --diagnose » pour voir ce qui manque." ;;
    pt:OPTMISS) echo "Faltam algumas peças opcionais (ícone da bandeja ou notificações). O Focus Relay funciona sem elas; execute «python3 main.py --diagnose» para ver o que falta." ;;
    de:OPTMISS) echo "Einige optionale Teile fehlen (Tray-Symbol oder Benachrichtigungen). Focus Relay funktioniert auch ohne sie; „python3 main.py --diagnose“ zeigt, was fehlt." ;;
    it:OPTMISS) echo "Mancano alcune parti opzionali (icona nell'area di notifica o notifiche). Focus Relay funziona anche senza; esegui «python3 main.py --diagnose» per vedere cosa manca." ;;
    nl:OPTMISS) echo "Enkele optionele onderdelen ontbreken (systeemvakpictogram of meldingen). Focus Relay werkt ook zonder; voer “python3 main.py --diagnose” uit om te zien wat er ontbreekt." ;;
    ru:OPTMISS) echo "Некоторые необязательные компоненты отсутствуют (значок в трее или уведомления). Focus Relay работает и без них; запустите «python3 main.py --diagnose», чтобы увидеть, чего не хватает." ;;
    ja:OPTMISS) echo "オプションの部品が一部不足しています（トレイアイコンまたは通知）。Focus Relay はそれらがなくても動作します。「python3 main.py --diagnose」で不足しているものを確認できます。" ;;
    ko:OPTMISS) echo "일부 선택 구성 요소가 없습니다(트레이 아이콘 또는 알림). Focus Relay는 없어도 동작합니다. 'python3 main.py --diagnose'로 무엇이 없는지 확인할 수 있습니다." ;;
    zh:OPTMISS) echo "缺少一些可选组件（托盘图标或通知）。没有它们 Focus Relay 也能运行；运行“python3 main.py --diagnose”可查看缺少什么。" ;;
    *:OPTMISS) echo "Some optional pieces are missing (tray icon and/or notifications). Focus Relay works without them; run “python3 main.py --diagnose” to see what is missing." ;;
  esac
}

INSTALL_PACKAGES=1
PACKAGES_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --no-packages) INSTALL_PACKAGES=0 ;;
    --packages-only) PACKAGES_ONLY=1 ;;
  esac
done
if [ "${FR_NO_PACKAGES:-}" = 1 ]; then INSTALL_PACKAGES=0; fi

# ---------------------------------------------------------------- paquetes del sistema (por distribución)
PM=""; PM_CMD=""; SUDO=""; UPDATED=0
CORE=""; GI=""; IND1=""; IND2=""; NOTIFY=""

detect_pm() {
  if [ -n "${FR_PM:-}" ]; then echo "$FR_PM"; return 0; fi
  for p in apt-get dnf yum pacman zypper apk xbps-install; do
    if command -v "$p" >/dev/null 2>&1; then echo "$p"; return 0; fi
  done
  return 0
}

# CORE = imprescindibles (Python, venv/pip y tkinter); GI = PyGObject; IND1/IND2 = AppIndicator (el nombre cambia según
# la versión de la distribución: se prueba el primero y, si no existe, el segundo); NOTIFY = notify-send.
set_packages() {
  case "$PM" in
    apt-get)      # Debian, Ubuntu, Mint, Pop!_OS, elementary, Zorin, Kali, Raspberry Pi OS…
      PM_CMD="apt-get install -y"
      CORE="python3 python3-venv python3-pip python3-tk"; GI="python3-gi"
      IND1="gir1.2-ayatanaappindicator3-0.1"; IND2="gir1.2-appindicator3-0.1"; NOTIFY="libnotify-bin" ;;
    dnf|yum)      # Fedora, RHEL, Rocky, AlmaLinux, Nobara, Amazon Linux…
      PM_CMD="$PM install -y"
      CORE="python3 python3-pip python3-tkinter"; GI="python3-gobject"
      IND1="libayatana-appindicator-gtk3"; IND2="libappindicator-gtk3"; NOTIFY="libnotify" ;;
    pacman)       # Arch, Manjaro, EndeavourOS, CachyOS…
      PM_CMD="pacman -S --needed --noconfirm"
      CORE="python python-pip tk"; GI="python-gobject"
      IND1="libayatana-appindicator"; IND2="libappindicator-gtk3"; NOTIFY="libnotify" ;;
    zypper)       # openSUSE Tumbleweed / Leap, SLE
      PM_CMD="zypper --non-interactive install"
      CORE="python3 python3-pip python3-tk"; GI="python3-gobject"
      IND1="typelib-1_0-AyatanaAppIndicator3-0_1"; IND2="typelib-1_0-AppIndicator3-0_1"; NOTIFY="libnotify-tools" ;;
    apk)          # Alpine, postmarketOS (musl: pip puede necesitar compilar, de ahí las herramientas de compilación)
      PM_CMD="apk add"
      CORE="python3 py3-pip python3-tkinter build-base linux-headers python3-dev libffi-dev"; GI="py3-gobject3"
      IND1="libayatana-appindicator"; IND2="libappindicator"; NOTIFY="libnotify" ;;
    xbps-install) # Void
      PM_CMD="xbps-install -Sy"
      CORE="python3 python3-pip python3-tkinter"; GI="python3-gobject"
      IND1="libayatana-appindicator"; IND2="libappindicator"; NOTIFY="libnotify" ;;
    *) PM_CMD="" ;;
  esac
}

# Ejecuta un comando como root (o solo lo muestra con FR_DRY_RUN=1).
run_root() {
  if [ "${FR_DRY_RUN:-}" = 1 ]; then echo "+ $*"; return 0; fi
  if [ -n "$SUDO" ]; then "$SUDO" "$@"; else "$@"; fi
}

# shellcheck disable=SC2086
pm_install() {
  if run_root $PM_CMD "$@"; then return 0; fi
  if [ "$PM" = "apt-get" ] && [ "$UPDATED" = 0 ]; then     # listas de paquetes viejas: se refrescan una vez y se reintenta
    UPDATED=1
    run_root apt-get update && run_root $PM_CMD "$@"
    return $?
  fi
  return 1
}

generic_requirements() {
  echo "  - Python 3.9+ (with venv and pip)"
  echo "  - tkinter (python3-tk / python3-tkinter / tk)"
  echo "  - PyGObject + AppIndicator typelib (optional: tray icon)"
  echo "  - notify-send (optional: notifications)"
}

install_system_packages() {
  PM=$(detect_pm)
  set_packages
  if [ -z "$PM_CMD" ]; then
    say NOPM
    generic_requirements
    return 0
  fi
  echo "==> $PM: $CORE $GI $IND1 $NOTIFY"
  if [ "$(id -u)" = 0 ]; then
    SUDO=""
  elif command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  elif command -v doas >/dev/null 2>&1; then
    SUDO="doas"
  elif [ "${FR_DRY_RUN:-}" != 1 ]; then
    say NOROOT
    echo "  $PM_CMD $CORE $GI $IND1 $NOTIFY"
    return 0
  fi
  if [ -n "$SUDO" ]; then say SUDO; fi
  # Lo normal: todo de una vez (una sola contraseña). Si algún paquete opcional no existe en esta versión de la
  # distribución, se instala primero lo imprescindible y luego lo opcional pieza por pieza, sin abortar por ello.
  # shellcheck disable=SC2086
  if pm_install $CORE $GI $IND1 $NOTIFY; then return 0; fi
  # shellcheck disable=SC2086
  pm_install $CORE || true
  # shellcheck disable=SC2086
  pm_install $GI || true
  # shellcheck disable=SC2086
  pm_install $IND1 || pm_install $IND2 || true
  # shellcheck disable=SC2086
  pm_install $NOTIFY || true
  return 0
}

if [ "$INSTALL_PACKAGES" = 1 ]; then install_system_packages; fi
if [ "$PACKAGES_ONLY" = 1 ]; then exit 0; fi

# ---------------------------------------------------------------- Python y entorno propio
if [ -n "${PYTHON:-}" ]; then
  CANDIDATES="$PYTHON"
else
  CANDIDATES="python3 python3.13 python3.12 python3.11 python3.10 python3.9 /usr/bin/python3"
fi
# Se elige el primer Python (3.9+) con tkinter y, de preferencia, también PyGObject (bandeja): así no importa que otro
# `python3` (pyenv, conda, uv…) tape al del sistema, que es el que trae esas bibliotecas.
PY=""; HAVE_PY=0
for need_gi in 1 0; do
  for c in $CANDIDATES; do
    command -v "$c" >/dev/null 2>&1 || continue
    "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1 || continue
    HAVE_PY=1
    "$c" -c 'import tkinter' >/dev/null 2>&1 || continue
    if [ "$need_gi" = 1 ] && ! "$c" -c 'import gi' >/dev/null 2>&1; then continue; fi
    PY="$c"
    break 2
  done
done
if [ -z "$PY" ]; then
  if [ "$HAVE_PY" = 1 ]; then
    say NOTK
  else
    say NOPY
    echo "  PYTHON=python3.12 ./install_linux.sh"
  fi
  exit 1
fi
# Un .venv a medias (p. ej. se interrumpió o falta python3-venv) o roto (la distribución cambió de Python) se rehace.
if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c 'import sys' >/dev/null 2>&1; then
  rm -rf .venv
  if ! "$PY" -m venv --system-site-packages .venv; then
    rm -rf .venv
    say NOVENV
    exit 1
  fi
fi
say DEPS
if ! .venv/bin/python -m pip install --upgrade pip -r requirements.txt; then
  say PIPFAIL
  exit 1
fi
.venv/bin/python autostart/install_autostart.py --menu

# Piezas opcionales: se comprueba lo que quedó de verdad instalado (no lo que se intentó instalar).
OPT_OK=1
.venv/bin/python -c '
import gi
for mod in ("AyatanaAppIndicator3", "AppIndicator3"):
    try:
        gi.require_version(mod, "0.1")
        raise SystemExit(0)
    except ValueError:
        pass
raise SystemExit(1)
' >/dev/null 2>&1 || OPT_OK=0
command -v notify-send >/dev/null 2>&1 || OPT_OK=0
echo
if [ "$OPT_OK" = 0 ]; then say OPTMISS; fi
say DONE
