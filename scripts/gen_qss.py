"""Генерация QSS из дизайн-токенов (docs/dev/design/tokens.json).

Этап 1 плана «Дизайн-система»: tokens.json → showtime.qss (шаблон с
%(имя)s-подстановками). Запуск:
    pipenv run python scripts/gen_qss.py            # тема по умолчанию (dark)
    pipenv run python scripts/gen_qss.py --theme light
Итог пишется в src/app/ui/showtime.qss.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENS_PATH = ROOT / "docs" / "dev" / "design" / "tokens.json"
TEMPLATE_PATH = ROOT / "scripts" / "qss_template.qss"
OUTPUT_PATH = ROOT / "src" / "app" / "ui" / "showtime.qss"


def flatten_tokens(theme: dict, prefix: str = "") -> dict[str, str]:
    """Развернуть вложенные токены в плоский словарь key_subkey → значение."""
    flat: dict[str, str] = {}
    for key, value in theme.items():
        if key.startswith("$"):
            continue
        name = f"{prefix}{key}" if not prefix else f"{prefix}_{key}"
        if isinstance(value, dict):
            flat.update(flatten_tokens(value, name))
        else:
            flat[name] = str(value)
    return flat


def collect_tokens(tokens: dict, theme_name: str) -> dict[str, str]:
    """Все подстановки шаблона: тема + типографика + геометрия.

    Секции geometry/typography кладутся с префиксом (geometry_*),
    вложенные ключи разворачиваются: geometry_radius_sm и т.д.
    """
    result = flatten_tokens(tokens["themes"][theme_name])
    result["theme"] = theme_name
    for section in ("typography", "geometry"):
        result.update(flatten_tokens(tokens[section], section))
    # шаблон ссылается на geometry.radius.sm как %(geometry_radius_sm)s —
    # flatten_tokens уже даёт geometry_radius_sm; алиасы space_*/sizes
    # лежат глубже — их ключи тоже с префиксами секций:
    #   typography.sizes.text_sm -> typography_sizes_text_sm
    #   geometry.space.1         -> geometry_space_1
    #   geometry.control.button_height -> geometry_control_button_height
    # Шаблон использует короткие имена (space_1, …) — добавим алиасы.
    result.update(flatten_tokens(tokens["geometry"]["space"], "space"))
    result.update(flatten_tokens(tokens["geometry"]["radius"], "radius"))
    result.update(flatten_tokens(tokens["geometry"]["control"], "control"))
    result.update(flatten_tokens(tokens["typography"]["sizes"], "size"))
    return result


def generate_qss(theme_name: str = "dark") -> str:
    """Сгенерировать QSS-текст для темы. KeyError — неизвестный токен."""
    tokens = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    values = collect_tokens(tokens, theme_name)
    try:
        return template % values
    except KeyError as error:
        raise SystemExit(
            f"[gen_qss] токен {error} отсутствует в tokens.json " f"(тема {theme_name})"
        ) from None


def check_output(qss: str) -> None:
    """Не осталось ли непредставленных %-подстановок."""
    leftovers = [line for line in qss.splitlines() if "%(" in line]
    if leftovers:
        raise SystemExit(f"[gen_qss] незаполненные токены: {leftovers[:5]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерация showtime.qss")
    parser.add_argument(
        "--theme",
        default=None,
        help="имя темы из tokens.json (по умолчанию — все: dark и light)",
    )
    args = parser.parse_args()
    themes = (args.theme,) if args.theme else ("dark", "light")
    for theme in themes:
        qss = generate_qss(theme)
        check_output(qss)
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        name = "showtime.qss" if theme == "dark" else f"showtime-{theme}.qss"
        output = OUTPUT_PATH.parent / name
        output.write_text(qss, encoding="utf-8")
        print(f"[gen_qss] {output} (theme={theme})")


if __name__ == "__main__":
    main()
