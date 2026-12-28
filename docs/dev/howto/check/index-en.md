[Select Language](index.md)
[Разработка](../../index-en.md) >
[How-to](../index-en.md) >
[Project checks](index-en.md)


# Project checks

## Single gate

All static checks live in one script, and both pipelines call that same script,
so the set of steps is not duplicated in CI:

```bash
scripts/check-quality.sh
```

The script runs under `set -e` and stops at the first red step, so the last
`==>` printed in the log is the one that failed. The set:

- `black --check --line-length=88 src` — formatting of `src/`, the same gate as
  in pre-commit (fix with `black --line-length=88 src`);
- `ruff check .` — lint of the whole repository;
- `pylint src --disable=all --enable=E,W` — fails only on category `E`, while
  category `W` is printed as a report;
- `mypy src` — static types;
- `scripts/check-pylint-annotations.py` — `no-name-in-module` is suppressed only
  with `disable-next` on a separate line;
- `scripts/check-plan-refs.py` — no plan decision numbers and no stage wording
  in code or docs;
- `scripts/check-ui-literals.py` — no Cyrillic literals in the UI layer;
- `scripts/check-translations.py` — every `_()` string exists in
  `locale/<lang>/LC_MESSAGES/showtime.po`; an empty `msgstr` or a `.mo` older
  than the `.po` is an error (fixed with `scripts/build-translations.py`);
- `scripts/check-docs.py` — structure of `docs/`, breadcrumbs, links and
  `#...` anchors, ru/en heading parity, `mkdocs.yml` `nav` coverage, hotkey
  tables and script context are cross-checked against the code.

The script prepares its own environment: it exports `PYTHONPATH=src`, takes the
interpreter and tools from `VENV_PATH` (`.venv` by default), and runs
`check-docs.py` with `QT_QPA_PLATFORM=offscreen`. From the repository root it
needs neither an activated environment nor `pipenv run`.

Tests are not part of the gate: they are a separate pipeline step.

### pylint: E fails, W is a report

Existing warnings (about fifty `W`) are accepted as known debt: the gate fails
only on errors. pylint exit codes are a bitmask, which matters when reading the
log: `2` — errors, `4` — warnings, `6` — both. The script accepts `0` and `4`
and fails the step on any other code.

### no-name-in-module annotations (PySide6)

False positives of pylint on Qt imports are suppressed only with `disable-next`
on a separate line before the import. The inline form on the import line
(`from PySide6.QtCore import Qt  # pylint: disable=no-name-in-module`) is
forbidden: it merges with the code and breaks import reordering by tools. The
check is `scripts/check-pylint-annotations.py` (inline on imports — WARNING,
`disable-next` not before an import — ERROR).

### Docstrings in ruff (D rules)

Missing docstrings (D100–D107) are still disabled in `ruff.toml` `ignore` so
that they do not block the pipeline: categories are removed from `ignore` as
docstrings are written and then become mandatory. Other D rules (docstring text
format) already apply.

## CI

Both pipelines call `scripts/check-quality.sh` and do not list steps on their
own, so a green local run and a green pipeline agree on the set of checks:

- GitHub Actions, `.github/workflows/quality.yml` — the script, then tests
  under `xvfb`;
- GitFlic, `gitflic-ci.yaml` — the script, then tests inside the
  `ci/Dockerfile` container; the pipeline runs on a self-hosted Docker agent
  (cloud GitFlic has no free public runners). Agent setup —
  [GitFlic Runner agent](../gitflic-runner/index-en.md).

Agreeing on the set does not mean agreeing on the environment: the runner has
two vCPUs and a different set of audio devices, so for wall-clock tests a local
green run does not prove a green run on the runner.

## Tests

```bash
source .venv/bin/activate

# the whole suite
pytest -q

# as in CI: environment-dependent and timing tests are excluded by markers
pytest -q -m "not env_dependent and not flaky"

# coverage report by module
pytest -q --cov=app --cov-report=term

# a specific file and a specific test
pytest tests/test_channel_base.py -q
pytest tests/test_linker.py::test_cartesian_expansion_protocols_sources_targets -q
```

## Notes

- Qt tests run headless: `tests/conftest.py` sets `QT_QPA_PLATFORM=offscreen`
  before importing PySide6 and creates a single `QApplication` per session.
- The package is resolved from `src/` via `pythonpath = src` (see
  `pytest.ini`).
- ruff `D` rules (docstrings) are disabled for `tests/**` (see `ruff.toml`).
- Integration tests (`tests/test_integration_host.py`) build the full app
  (`Config → Host → run()`) on a temporary config and exercise end-to-end
  channel flows without a GUI.
- Do not run `ruff format` over `src/`: its `line-length = 99` while `black`
  uses 88, so the two formatters start to disagree. Tests are linted with
  `ruff check`; the format of `tests/` is not covered by a format gate, because
  part of the existing files is not formatted for `ruff format`.
- `.mo` is not stored in git (`locale/*/LC_MESSAGES/*.mo` is in `.gitignore`):
  after editing the `.po` rebuild it with `scripts/build-translations.py`,
  otherwise the interface stays English and the gate reports that the `.mo` is
  older than the `.po`.
