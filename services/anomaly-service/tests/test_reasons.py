"""The reason text: template, LLM rewrite, fallbacks, and what leaves the cluster (decision 042)."""

import json
import re

import httpx
import pytest
from conftest import course

from app import model, reasons
from app.features import Record, build_rows

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@pytest.fixture
def flagged_rows():
    planted = course(odd={0: "fade", 1: "weekday", 2: "streak", 3: "late"}, seed=7)
    data = [Record.parse(i) for c in (planted, course(seed=2), course(seed=3)) for i in c]
    return [flag.row for flag in model.find(build_rows(data), 0.05)]


def test_templates_name_the_strongest_signal(flagged_rows):
    texts = [reasons.template(row) for row in flagged_rows]
    assert all(t[0].isupper() and t.endswith(".") for t in texts)
    joined = " ".join(texts)
    for phrase in ("missed the last", "fell from", "absent on mondays", "minutes late"):
        assert phrase in joined.lower(), phrase


def test_without_a_key_the_llm_is_not_called(others, flagged_rows):
    result = reasons.explain(flagged_rows)
    assert {r.source for r in result} == {reasons.ReasonSource.TEMPLATE}
    assert not others.groq_bodies


def test_llm_rewrites_and_sees_no_id_name_or_email(others, flagged_rows, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    result = reasons.explain(flagged_rows)
    assert {r.source for r in result} == {reasons.ReasonSource.LLM}
    assert all(r.text.startswith("LLM: ") for r in result)
    sent = b"".join(others.groq_bodies).decode()
    assert not UUID.search(sent)  # no student, course, teacher or session id
    assert "@" not in sent and "example.com" not in sent
    body = json.loads(others.groq_bodies[0])
    assert body["model"] and body["response_format"] == {"type": "json_object"}
    # gpt-oss reasons before it answers; with the default effort a batch of 25 ran out of output
    # tokens and Groq refused the cut-off JSON (400)
    assert body["reasoning_effort"] == "low"


def test_no_reasoning_effort_is_sent_when_it_is_empty(others, flagged_rows, monkeypatch):
    """For a model that does not reason (GROQ_REASONING_EFFORT="")."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_REASONING_EFFORT", "")
    reasons.explain(flagged_rows)
    assert "reasoning_effort" not in json.loads(others.groq_bodies[0])


@pytest.mark.parametrize(
    "failure",
    ["down", "429", "not_json", "wrong_shape", "too_long", "float_n", "bool_n", "n_out_of_range"],
)
def test_any_llm_failure_keeps_the_template(others, flagged_rows, monkeypatch, failure):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    if failure == "down":
        others.down.add("api.groq.com")
    elif failure == "429":
        others.status["api.groq.com"] = 429
    elif failure == "not_json":
        others.groq_answer = "Sure! Here are the reasons:"
    elif failure == "wrong_shape":
        others.groq_answer = {"notes": []}
    elif failure == "too_long":
        others.groq_answer = {"reasons": [{"n": 1, "text": "x" * (reasons.MAX_TEXT + 1)}]}
    elif failure == "float_n":  # 1.0 == 1 in Python: must not pass as item 1
        others.groq_answer = {"reasons": [{"n": 1.0, "text": "Float."}]}
    elif failure == "bool_n":
        others.groq_answer = {"reasons": [{"n": True, "text": "Bool."}]}
    else:
        others.groq_answer = {"reasons": [{"n": 999, "text": "Nobody."}]}
    result = reasons.explain(flagged_rows)
    assert [r.text for r in result] == [reasons.template(row) for row in flagged_rows]
    assert {r.source for r in result} == {reasons.ReasonSource.TEMPLATE}


def test_a_partial_answer_mixes_llm_and_template(flagged_rows, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    result = reasons.explain(flagged_rows, rewrite=lambda items: {1: "Short note."})
    assert result[0] == reasons.Reason("Short note.", reasons.ReasonSource.LLM)
    assert all(r.source == reasons.ReasonSource.TEMPLATE for r in result[1:])


def test_a_rewriter_with_bad_numbers_cannot_crash_the_scan(flagged_rows, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    result = reasons.explain(flagged_rows, rewrite=lambda items: {0: "x", 99: "y", 1.0: "z"})
    assert {r.source for r in result} == {reasons.ReasonSource.TEMPLATE}


def test_rows_go_in_batches(monkeypatch, flagged_rows):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    sizes = []

    def rewrite(items):
        sizes.append(len(items))
        if len(sizes) == 1:
            raise httpx.ReadTimeout("slow")
        return {}

    rows = (flagged_rows * reasons.BATCH)[: reasons.BATCH + 3]
    reasons.explain(rows, rewrite=rewrite)
    assert sizes == [reasons.BATCH, 3]  # a failed batch does not stop the next one


def test_a_rate_limit_is_retried_once_after_the_wait_groq_asks_for(
    others, flagged_rows, monkeypatch
):
    """Groq's free tier answers 429 when two batches come close together (decision 042)."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    others.groq_429 = ["3"]
    result = reasons.explain(flagged_rows)
    assert others.waits == [3.0]
    assert {r.source for r in result} == {reasons.ReasonSource.LLM}


def test_a_long_rate_limit_keeps_the_template_without_waiting(others, flagged_rows, monkeypatch):
    """A scan never waits minutes for the LLM: the template is good enough."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    others.groq_429 = ["600"]
    result = reasons.explain(flagged_rows)
    assert others.waits == []
    assert {r.source for r in result} == {reasons.ReasonSource.TEMPLATE}


@pytest.mark.parametrize(
    ("text", "expected"),
    [("7", 7.0), ("21.3s", 21.3), ("1m2.5s", 62.5), ("450ms", 0.45), ("", None), ("soon", None)],
)
def test_groq_durations_are_read(text, expected):
    assert (
        reasons.seconds(text) == pytest.approx(expected)
        if expected
        else reasons.seconds(text) is None
    )


def test_the_retry_waits_for_the_token_window_groq_names():
    response = httpx.Response(429, headers={"x-ratelimit-reset-tokens": "21.3s"})
    assert reasons.retry_wait(response) == pytest.approx(21.3)
    assert reasons.retry_wait(httpx.Response(429)) == 2.0  # no hint: a short pause
    both = {"x-ratelimit-reset-tokens": "21.3s", "x-ratelimit-reset-requests": "4m19s"}
    assert reasons.retry_wait(httpx.Response(429, headers=both)) == pytest.approx(21.3)
    assert reasons.retry_wait(httpx.Response(429, headers={"retry-after": "120"})) is None
