#!/usr/bin/env bash
# Самопроверка гейта: каждая инъекция обязана валить СВОЙ шаг check-quality.sh.
#
# Скрипт МЕНЯЕТ рабочее дерево (дописывает по одной строке в целевые файлы) и
# откатывает правку через `git checkout -- <файл>`. Поэтому сначала требует,
# чтобы целевые файлы были чистыми: иначе откат сотрёт незакоммиченную работу.
#
# Не входит в check-quality.sh намеренно: гейт обязан быть неразрушающим.
#
# Запуск из корня репозитория:
#     scripts/probe-gates.sh                 # все инъекции (долго, ~5 прогонов гейта)
#     scripts/probe-gates.sh black ruff      # только выбранные шаги
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

CONST=src/app/lib/constants.py
UI=src/app/lib/component/ui/main/label_text.py
DOC=docs/dev/arch/index-ru.md
TARGETS=("$CONST" "$UI" "$DOC")

for f in "${TARGETS[@]}"; do
    if [ ! -f "$f" ]; then
        echo "ОТКАЗ: нет файла $f" >&2
        exit 2
    fi
    if ! git diff --quiet -- "$f" || ! git diff --cached --quiet -- "$f"; then
        echo "ОТКАЗ: $f изменён (рабочее дерево или индекс) — откат сотрёт правку." >&2
        echo "Закоммить или убери правку и запусти снова." >&2
        exit 2
    fi
done

restore() {
    for f in "${TARGETS[@]}"; do
        git checkout -- "$f" 2>/dev/null || true
    done
}
trap restore EXIT INT TERM

probe() { # probe <имя шага> <файл, в который внедряем нарушение>
    local name="$1" file="$2"
    local out rc last
    out=$(scripts/check-quality.sh 2>&1)
    rc=$?
    last=$(printf '%s\n' "$out" | grep '^==> ' | tail -1)
    echo "PROBE $name: rc=$rc last_step=\"$last\""
    if [ "$rc" -eq 0 ]; then
        echo "    ПРОВАЛ: инъекция не уронила гейт"
    fi
    printf '%s\n' "$out" | tail -3 | sed 's/^/    /'
    git checkout -- "$file"
}

SELECTED=("$@")
run() { # run <имя> <функция инъекции>
    local name="$1"
    shift
    if [ "${#SELECTED[@]}" -gt 0 ]; then
        local hit=0 name2
        for name2 in "${SELECTED[@]}"; do
            [ "$name2" = "$name" ] && hit=1
        done
        [ "$hit" -eq 0 ] && return 0
    fi
    "$@"
}

inject_black() {
    printf '\ndef probe_black( a,b ):\n    return a+b\n' >>"$CONST"
    probe black "$CONST"
}
inject_ruff() {
    printf '\nprobe_lambda = lambda x: x\n' >>"$CONST"
    probe ruff "$CONST"
}
inject_pylint() {
    printf '\n\ndef probe_pylint(a):\n    return a\n\n\nprobe_pylint(1, 2)\n' >>"$CONST"
    probe pylint "$CONST"
}
inject_mypy() {
    printf '\n\ndef probe_mypy() -> int:\n    return "x"\n' >>"$CONST"
    probe mypy "$CONST"
}
inject_plan_refs() {
    printf '\n# Сделано на этапе 5.\n' >>"$CONST"
    probe plan_refs "$CONST"
}
inject_ui_literals() {
    printf '\nprobe_literal = "Привет"\n' >>"$UI"
    probe ui_literals "$UI"
}
inject_check_docs() {
    printf '\n[Битая ссылка](nope/index-ru.md)\n' >>"$DOC"
    probe check_docs "$DOC"
}

run black inject_black
run ruff inject_ruff
run pylint inject_pylint
run mypy inject_mypy
run plan_refs inject_plan_refs
run ui_literals inject_ui_literals
run check_docs inject_check_docs

echo "--- git status после проб (должно быть пусто по целевым файлам) ---"
git status --short "${TARGETS[@]}"
