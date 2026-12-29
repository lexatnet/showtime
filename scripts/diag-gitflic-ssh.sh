#!/usr/bin/env bash
# Диагностика SSH-доступа к GitFlic: только читает, ничего не меняет.
#
# Нужна, когда `git ls-remote`/push висит или рвётся: проверяет маршрут, баннер
# SSH-сервера, ключ, алиас из ~/.ssh/config и оба пути (ssh и https) в одном
# прогоне. Полный лог `ssh -vvv` остаётся в `.tmp/ssh-gitflic.log`.
#
# Параметры в репозитории не хранятся: remote берётся из текущего клона
# (`git remote get-url origin`), алиас и файл ключа — из `ssh -G <алиас>`.
# Флаги ниже нужны только для чужого клона или нестандартной раскладки.
#
# Запуск из корня репозитория:
#     scripts/diag-gitflic-ssh.sh
#     scripts/diag-gitflic-ssh.sh --remote git@my.host:owner/repo.git
#     scripts/diag-gitflic-ssh.sh --alias my.host --key ~/.ssh/my.key
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

LOG=.tmp/ssh-gitflic.log
REMOTE=${GITFLIC_REMOTE:-}
ALIAS_OVERRIDE=${GITFLIC_ALIAS:-}
KEY_OVERRIDE=${GITFLIC_KEY:-}
HTTPS_OVERRIDE=${GITFLIC_HTTPS:-}

usage() {
    sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --remote) REMOTE="$2"; shift 2 ;;
        --alias) ALIAS_OVERRIDE="$2"; shift 2 ;;
        --key) KEY_OVERRIDE="$2"; shift 2 ;;
        --https) HTTPS_OVERRIDE="$2"; shift 2 ;;
        -h|--help) usage 0 ;;
        *) echo "неизвестный аргумент: $1" >&2; usage 2 ;;
    esac
done

[ -n "$REMOTE" ] || REMOTE=$(git remote get-url origin 2>/dev/null || true)
if [ -z "$REMOTE" ]; then
    echo "нет remote: укажите --remote или задайте GITFLIC_REMOTE" >&2
    exit 2
fi

# ssh-форма: [user@]host:path либо ssh://[user@]host[:port]/path
ALIAS=""
SSH_USER=git
PATH_PART=""
case "$REMOTE" in
    ssh://*)
        body=${REMOTE#ssh://}
        authority=${body%%/*}
        PATH_PART=${body#*/}
        SSH_USER=${authority%%@*}
        [ "$SSH_USER" = "$authority" ] && SSH_USER=git
        ALIAS=${authority##*@}
        ALIAS=${ALIAS%%:*}
        ;;
    *:*/*)
        authority=${REMOTE%%:*}
        PATH_PART=${REMOTE#*:}
        SSH_USER=${authority%%@*}
        [ "$SSH_USER" = "$authority" ] && SSH_USER=git
        ALIAS=${authority##*@}
        ;;
    *)
        PATH_PART=$(printf '%s' "$REMOTE" | sed -E 's#^[a-z]+://[^/]+/##')
        ;;
esac
[ -n "$ALIAS_OVERRIDE" ] && ALIAS="$ALIAS_OVERRIDE"

PATH_PART=${PATH_PART#/}
OWNER=${PATH_PART%%/*}
REPO=$(basename "$PATH_PART" .git)

HOST=$ALIAS
if [ -n "$ALIAS" ]; then
    resolved=$(ssh -G "$ALIAS" 2>/dev/null | awk '$1 == "hostname" {print $2; exit}')
    [ -n "$resolved" ] && HOST="$resolved"
fi
[ -n "$HOST" ] || HOST=gitflic.ru

KEY=$KEY_OVERRIDE
if [ -z "$KEY" ] && [ -n "$ALIAS" ]; then
    KEY=$(ssh -G "$ALIAS" 2>/dev/null | awk '$1 == "identityfile" {print $2; exit}')
fi

case "$KEY" in
    "~/"*) KEY="$HOME/${KEY#\~/}" ;;
esac

if [ -n "$HTTPS_OVERRIDE" ]; then
    HTTPS="$HTTPS_OVERRIDE"
elif [ "$HOST" = "gitflic.ru" ] && [ -n "$OWNER" ] && [ -n "$REPO" ]; then
    HTTPS="https://$HOST/project/$OWNER/$REPO.git"
else
    HTTPS=""
fi

echo "remote:  $REMOTE"
echo "алиас:   ${ALIAS:-(нет: https-remote)}"
echo "хост:    $HOST"
echo "ключ:    ${KEY:-(не определён)}"
echo "owner:   ${OWNER:-?}/${REPO:-?}"
echo "https:   ${HTTPS:-(не выводится для этого хоста)}"

mkdir -p .tmp
hr() { printf '\n===== %s =====\n' "$1"; }

hr "окружение"
whoami
ssh -V 2>&1
uname -sr

hr "маршрут и внешний IP"
HOST_IP=$(getent ahostsv4 "$HOST" 2>/dev/null | awk 'NR == 1 {print $1}')
if [ -n "$HOST_IP" ]; then
    echo "IP хоста: $HOST_IP"
    ip -4 route get "$HOST_IP" 2>&1 | head -2
else
    echo "IP хоста не разрешился ($HOST)"
fi
printf 'внешний IP: '
curl -sS --max-time 10 https://ifconfig.me 2>&1 || echo "(не определился)"
echo
printf 'VPN-интерфейсы: '
ip -o link show 2>/dev/null | awk -F': ' '{print $2}' | grep -E '^(tun|wg|ppp|vpn)' | tr '\n' ' ' || true
echo

hr "TCP: баннер SSH-сервера (ожидается строка SSH-2.0-...)"
timeout 8 bash -c "exec 3<>/dev/tcp/$HOST/22 && head -c 120 <&3" 2>&1 \
    || echo "баннер не получен (сервер закрыл соединение или таймаут)"

hr "TCP: порт 443"
timeout 5 bash -c "cat < /dev/null > /dev/tcp/$HOST/443" 2>&1 \
    && echo "443 открыт" || echo "443 недоступен"

hr "ключ"
if [ -n "$KEY" ]; then
    ls -l "$KEY" 2>&1
    ssh-keygen -l -f "$KEY" 2>&1
else
    echo "(ключ не определён: нет --key и нет identityfile у алиаса)"
fi

hr "ssh -vvv (полный лог в $LOG)"
if [ -n "$ALIAS" ]; then
    timeout 25 ssh -vvv -o BatchMode=yes -o ConnectTimeout=10 -T "$SSH_USER@$ALIAS" \
        >"$LOG" 2>&1
    echo "exit=$?"
    grep -E "debug1: (Connecting|Connection established|Local version|Remote protocol|Server host key)|kex_exchange|Connection closed|Permission denied|Authenticated|no matching" \
        "$LOG" | tail -12
else
    : >"$LOG"
    echo "(ssh-remote не задан: проверка ssh-пути пропущена)"
fi

hr "git по SSH"
if [ -n "$ALIAS" ]; then
    timeout 25 git ls-remote "$REMOTE" 2>&1 | head -3
else
    echo "(пропущено)"
fi

hr "git по HTTPS (анонимно)"
if [ -n "$HTTPS" ]; then
    GIT_TERMINAL_PROMPT=0 timeout 25 git ls-remote "$HTTPS" 2>&1 | head -3
else
    echo "(https-путь не выводится для этого хоста)"
fi

hr "конфиг ssh для этого хоста"
if [ -n "$ALIAS" ]; then
    ssh -G "$ALIAS" 2>/dev/null \
        | grep -E "^(hostname|user|port|identityfile|pubkeyacceptedalgorithms|hostkeyalgorithms) " || true
else
    echo "(пропущено)"
fi

hr "git insteadOf"
git config --get-regexp 'url\..*\.insteadof' 2>/dev/null || echo "(нет)"

hr "готово"
echo "Полный ssh-лог: $LOG"
