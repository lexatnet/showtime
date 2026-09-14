#!/usr/bin/env bash
# Автоматическая установка агента GitFlic Runner (тип Docker) по официальной
# инструкции docs.gitflic.ru → Установка и запуск агента с типом Shell/Docker.
#
# Запуск:
#   sudo REG_URL='https://gitflic.ru' REG_TOKEN='<токен регистрации>' \
#        REG_TAGS='docker,showtime' scripts/setup-gitflic-runner.sh
#
# Обязательные переменные окружения:
#   REG_URL    — URL инстанса GitFlic (для облака: https://gitflic.ru)
#   REG_TOKEN  — токен регистрации (Компания → Настройки → CI/CD Агенты)
# Опционально:
#   REG_TAGS   — теги агента (по умолчанию: docker)
#   RUNNER_DIR — рабочий каталог агента (по умолчанию: /opt/gitflic-runner)
#   RUNNER_VERSION — версия runner.jar (по умолчанию: 4.12.2)
#   DEFAULT_IMAGE — CI-образ для задач (по умолчанию: showtime-ci из реестра проекта)
set -euo pipefail

REG_URL=${REG_URL:?REG_URL не задан (например https://gitflic.ru)}
REG_TOKEN=${REG_TOKEN:?REG_TOKEN не задан (Компания → Настройки → CI/CD Агенты)}
REG_TAGS=${REG_TAGS:-docker}
RUNNER_DIR=${RUNNER_DIR:-/opt/gitflic-runner}
RUNNER_VERSION=${RUNNER_VERSION:-4.12.2}
DEFAULT_IMAGE=${DEFAULT_IMAGE:-}

if [ "$(id -u)" -ne 0 ]; then
  echo "Запустите через sudo (нужны apt, создание пользователя, systemd)" >&2
  exit 1
fi

echo "==> Проверка Docker (агент типа Docker выполняет задачи в контейнерах)"
docker --version

echo "==> Зависимости: OpenJDK 11"
export DEBIAN_FRONTEND=noninteractive
apt-get update -yq
apt-get install -yq openjdk-11-jdk curl
java --version

echo "==> Пользователь gitflic-runner (в группе docker для запуска контейнеров)"
id -u gitflic-runner &>/dev/null || useradd -r -m -d /home/gitflic-runner -s /usr/sbin/nologin gitflic-runner
usermod -aG docker gitflic-runner

echo "==> Каталог агента ${RUNNER_DIR}"
mkdir -p "${RUNNER_DIR}"
cd "${RUNNER_DIR}"
if [ ! -f runner.jar ]; then
  echo "Скачивание runner.jar ${RUNNER_VERSION}"
  curl -fL "https://gitflic.ru/project/gitflic/runner/release/file/${RUNNER_VERSION}/runner.jar" \
       -o runner.jar
fi

echo "==> Регистрация агента"
java -jar runner.jar register \
  --url "${REG_URL}" \
  --registration-token "${REG_TOKEN}" \
  --tags "${REG_TAGS}"

echo "==> Конфигурация config/application.properties"
if [ ! -f config/application.properties ]; then
  echo "ОШИБКА: регистрация не создала config/application.properties — смотрите вывод выше" >&2
  exit 1
fi
{
  echo "runner.executor=docker"
  echo "runner.workingDir=${RUNNER_DIR}"
  echo "runner.helperDir=${RUNNER_DIR}"
  echo "logging.file.name=${RUNNER_DIR}/log/server.log"
  echo "logging.level.root=INFO"
  if [ -n "${DEFAULT_IMAGE}" ]; then
    echo "runner.defaultDockerImage=${DEFAULT_IMAGE}"
  fi
} > config/application.properties

chown -R gitflic-runner:gitflic-runner "${RUNNER_DIR}"

echo "==> systemd-юнит"
cat > /etc/systemd/system/gitflic-runner.service <<EOF
[Unit]
Description=GitFlic Runner agent (docker)
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
User=gitflic-runner
WorkingDirectory=${RUNNER_DIR}
ExecStart=/usr/bin/java -jar runner.jar start --config=config/application.properties
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now gitflic-runner.service
sleep 3
systemctl --no-pager status gitflic-runner.service || true

echo "OK. Агент запущен. Проверка: systemctl status gitflic-runner"
echo "Агент должен появиться: GitFlic → Компания → Настройки → CI/CD Агенты."
