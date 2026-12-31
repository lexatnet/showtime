"""Гейт согласия: запомненное решение, приоритеты и текст запроса."""

from pathlib import Path

import pytest

from app.lib.args.args import parser
from app.lib.config.code_consent import (
    CodeConsentError,
    ConsentAnswer,
    consent_request_text,
    resolve_code_policy,
)
from app.lib.config.consent_store import DECISION_ALLOW, DECISION_DENY

HOOK = Path("/tmp/hook.py")
MANIFEST = ["  hook.py  (11 B)"]


def policy(**overrides):
    """Политика с дефолтным кодом и переопределениями."""
    kwargs = dict(
        code_files=[HOOK],
        fingerprint="fp-abc",
        no_scripts=False,
        allow_code=False,
        trusted=False,
        manifest=MANIFEST,
        ask=None,
    )
    kwargs.update(overrides)
    return resolve_code_policy(**kwargs)


# ---------------------------------------------------------------------
# запомненное решение


def test_remembered_allow_without_asker():
    result = policy(remembered=DECISION_ALLOW)
    assert result.allow_files and result.allow_scripts
    assert result.reason == "remembered allow"
    assert result.fingerprint == "fp-abc"


def test_remembered_deny_without_asker_is_restricted():
    result = policy(remembered=DECISION_DENY)
    assert result.restricted
    assert not result.allow_files
    assert result.reason == "remembered deny"


def test_remembered_deny_still_error_without_any_decision():
    with pytest.raises(CodeConsentError):
        policy()


def test_unknown_remembered_decision_falls_through_to_ask():
    seen: list[str] = []

    def ask(text):
        seen.append(text)
        return True

    result = policy(remembered="maybe", ask=ask)
    assert result.reason == "consent granted"
    assert seen


def test_no_scripts_wins_over_remembered_allow():
    result = policy(remembered=DECISION_ALLOW, no_scripts=True)
    assert not result.allow_scripts
    assert not result.allow_files
    assert result.reason == "--no-scripts"


def test_allow_code_wins_over_remembered_deny():
    result = policy(remembered=DECISION_DENY, allow_code=True)
    assert result.allow_files and result.allow_scripts
    assert result.reason == "--allow-code"


def test_trusted_location_wins_over_remembered_deny():
    result = policy(remembered=DECISION_DENY, trusted=True)
    assert result.allow_files
    assert result.reason == "trusted location"


def test_no_code_ignores_remembered_deny():
    result = policy(code_files=[], fingerprint=None, remembered=DECISION_DENY)
    assert result.allow_files and result.allow_scripts
    assert result.reason == "no code"


# ---------------------------------------------------------------------
# ответ asker'а


def test_answer_with_remember_flag_is_accepted():
    answer = ConsentAnswer(granted=True, remember=True)
    result = policy(ask=lambda _text: answer)
    assert result.reason == "consent granted"


def test_plain_bool_answer_is_still_accepted():
    assert policy(ask=lambda _text: True).allow_files
    assert policy(ask=lambda _text: False).restricted


def test_declined_answer_is_restricted():
    result = policy(ask=lambda _text: ConsentAnswer(granted=False, remember=True))
    assert result.restricted
    assert result.reason == "consent declined"


def test_consent_answer_defaults_to_not_remember():
    assert ConsentAnswer(granted=True).remember is False


# ---------------------------------------------------------------------
# текст запроса и CLI


def test_request_text_explains_reset_and_revoke():
    text = consent_request_text(MANIFEST)
    assert "hook.py" in text
    assert "asks again" in text
    assert "--consent list" in text
    assert "--consent forget" in text


def test_consent_cli_arguments():
    assert parser.parse_args(["--consent", "list"]).consent == ["list"]
    assert parser.parse_args(["--consent", "forget", "all"]).consent == [
        "forget",
        "all",
    ]
    assert parser.parse_args(["--consent", "forget", "/tmp/c.json"]).consent == [
        "forget",
        "/tmp/c.json",
    ]
    assert parser.parse_args([]).consent is None


def test_defaults_keep_old_behavior():
    """Без remembered и без asker поведение прежнее: явная ошибка."""
    with pytest.raises(CodeConsentError) as error:
        policy()
    assert "--allow-code" in str(error.value)
