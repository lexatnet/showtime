#!/usr/bin/env bash
# Сборка сайта документации и публикация в зеркальный GitHub-репозиторий
# (ветка gh-pages → GitHub Pages).
#
# Требования:
#   - mkdocs + mkdocs-material в активном окружении (pipenv install --dev);
#   - переменные окружения:
#       DOCS_GH_REPO   — зеркальный репозиторий (owner/name), по умолчанию fract4lex/showtime;
#       DOCS_GH_BRANCH — ветка публикации, по умолчанию gh-pages;
#       GH_DEPLOY_KEY  — путь к приватному SSH-ключу deploy key с правом push в DOCS_GH_REPO.
#
# Локальная сборка без публикации: scripts/build-docs.sh --no-push
set -euo pipefail
cd "$(dirname "$0")/.."

GH_REPO="${DOCS_GH_REPO:-fract4lex/showtime}"
GH_BRANCH="${DOCS_GH_BRANCH:-gh-pages}"

echo "==> mkdocs build --strict"
pipenv run mkdocs build --strict

if [ "${1:-}" = "--no-push" ]; then
    echo "==> --no-push: сайт собран в site/, публикация пропущена"
    exit 0
fi

if [ -z "${GH_DEPLOY_KEY:-}" ]; then
    echo "GH_DEPLOY_KEY не задан — публикация пропущена (сайт собран в site/)" >&2
    exit 1
fi

echo "==> deploy site/ -> ${GH_REPO}#${GH_BRANCH}"
export GIT_SSH_COMMAND="ssh -i ${GH_DEPLOY_KEY} -o StrictHostKeyChecking=accept-new"
pipenv run mkdocs gh-deploy \
    --remote-name "docs-mirror" \
    --remote-branch "${GH_BRANCH}" \
    --repo "git@github.com:${GH_REPO}.git" \
    --force \
    --no-history
echo "==> published; GitHub Pages отдаст сайт через пару минут"
