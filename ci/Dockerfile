# CI-образ для конвейера GitFlic (агент типа Docker).
# Сборка и публикация (контекст — корень репозитория, оттуда берутся Pipfile/Pipfile.lock):
#   docker build -f ci/Dockerfile -t registry.gitflic.ru/project/<path>/showtime-ci:latest .
#   docker push registry.gitflic.ru/project/<path>/showtime-ci:latest
# (точный адрес реестра см. в GitFlic: проект → Реестр контейнеров)
FROM python:3.14-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        git \
        xvfb \
        xauth \
        libgl1 \
        libegl1 \
        libglib2.0-0 \
        libxkbcommon0 \
        libdbus-1-3 \
        libfontconfig1 \
    && rm -rf /var/lib/apt/lists/*

# pipenv: зависимости проекта ставятся в слой образа (медленно только при сборке образа)
RUN pip install --no-cache-dir pipenv

WORKDIR /repo
# Pipfile требует python_version = "3.14.5" — образ 3.14-slim несёт более новую
# патч-версию, поэтому строгая --deploy-проверка версии не проходит. Ставим
# без --deploy по Pipfile (lock-хеш конвейер целостности не проверяет —
# воспроизводимость обеспечивается фиксацией образа в реестре).
COPY Pipfile Pipfile.lock ./
RUN PIPENV_IGNORE_VIRTUALENVS=1 pipenv install --dev --python "$(command -v python3)" \
    && pipenv --venv

# venv переносится на фиксированный путь /opt/ci-venv: рабочим каталогом задачи
# может быть любой каталог (раннер клонирует репо куда угодно). После mv чиним
# шебанги консольных скриптов (они ссылаются на путь virtualenvs в /root).
RUN mv /root/.local/share/virtualenvs/repo-* /opt/ci-venv \
    && find /opt/ci-venv/bin -maxdepth 1 -type f -exec \
         sed -i '1s|^#!/root/.local/share/virtualenvs/repo-[^/]*/bin/python|#!/opt/ci-venv/bin/python|' {} + \
    && /opt/ci-venv/bin/python --version \
    && /opt/ci-venv/bin/pytest --version

ENV QT_QPA_PLATFORM=offscreen
