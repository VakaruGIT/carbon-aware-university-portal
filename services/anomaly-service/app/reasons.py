"""The reason a teacher reads (decision 042): a template from the strongest bad feature, then
rewritten by an LLM (Groq) into one plain sentence. Only numbers leave the cluster; any failure
keeps the template. The LLM never decides who is flagged."""

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import httpx

from app import config
from app.features import Row
from app.model import DROPPED, LATE_MINUTES, STREAK, WEEKDAY_GAP, WORSE_THAN_CLASS

log = logging.getLogger("anomaly-service")

BATCH = 25  # rows per Groq request: small prompts, far below the free-tier token limits
MAX_TEXT = 300  # characters of one rewritten reason; longer = not trusted, template kept

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None

SYSTEM_PROMPT = """You help a university teacher read attendance warnings.
You get a JSON list. Each item has a number "n", attendance figures of one student in one course,
and a draft reason. Rewrite each draft as one short, neutral sentence (at most 25 words) for the
teacher. Use only the figures given; write shares as percentages (0.88 is 88%). Do not guess
causes, do not judge the student, do not invent names.
Answer only with JSON: {"reasons": [{"n": <number>, "text": "<sentence>"}]}."""


class ReasonSource(StrEnum):
    LLM = "llm"
    TEMPLATE = "template"


@dataclass(frozen=True)
class Reason:
    text: str
    source: ReasonSource


def percent(value: float | None) -> str:
    return f"{round((value or 0) * 100)}%"


def template(row: Row) -> str:
    """The strongest one or two bad signals, in plain words."""
    signals: list[tuple[float, str]] = []
    if row.streak >= STREAK:
        signals.append((row.streak / 4, f"missed the last {row.streak} sessions"))
    if row.drop <= DROPPED:
        signals.append(
            (
                -row.drop,
                f"attendance fell from {percent(row.before_rate)} to "
                f"{percent(row.recent_rate)} in the last two weeks",
            )
        )
    if row.weekday_gap >= WEEKDAY_GAP and row.worst_weekday:
        signals.append((row.weekday_gap, f"is often absent on {row.worst_weekday}s"))
    if row.rate_vs_class <= WORSE_THAN_CLASS:
        signals.append(
            (
                -row.rate_vs_class,
                f"attends {percent(row.rate)} of sessions, the course average is "
                f"{percent(row.class_rate)}",
            )
        )
    if row.late >= LATE_MINUTES:
        signals.append((row.late / 10, f"checks in {round(row.late)} minutes late on average"))
    if not signals:
        return "Attendance looks unlike the rest of the course."
    signals.sort(key=lambda signal: -signal[0])
    text = "; ".join(text for _, text in signals[:2])
    return text[0].upper() + text[1:] + "."


def prompt(rows: list[Row], drafts: list[str]) -> list[dict]:
    """The only data that leaves the cluster: a number per item, figures, the draft. No id,
    name, e-mail or course: the number means something only inside this one request."""
    return [
        {"n": n, "figures": row.numbers(), "draft": draft}
        for n, (row, draft) in enumerate(zip(rows, drafts, strict=True), start=1)
    ]


# Groq's free tier limits tokens per minute (8 000 for our model): a second batch often gets a
# 429. It is retried once, after the wait Groq asks for (retry-after, or the reset of the token
# window). A loop scan has time; a wait over a minute keeps the template instead.
MAX_RETRY_WAIT = 60.0  # seconds
SLEEP = time.sleep  # tests replace it


def seconds(text: str | None) -> float | None:
    """Groq's durations: "7", "21.3s", "1m2.5s", "450ms"; None when unreadable."""
    if not text:
        return None
    match = re.fullmatch(r"(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)(ms|s)?)?", text.strip())
    if not match or not any(match.groups()):
        return None
    minutes, value, unit = match.groups()
    total = float(minutes or 0) * 60
    if value:
        total += float(value) / 1000 if unit == "ms" else float(value)
    return total


def retry_wait(response: httpx.Response) -> float | None:
    """Seconds to wait before the one retry of a 429, or None when it is not worth waiting."""
    found = [
        seconds(response.headers.get(name))
        for name in ("retry-after", "x-ratelimit-reset-tokens")  # not the requests window: minutes
    ]
    wait = max((w for w in found if w is not None), default=2.0)
    return wait if wait <= MAX_RETRY_WAIT else None


def ask_groq(items: list[dict]) -> dict[int, str]:
    """One chat completion; {n: text} for the items it answered well. Raises on any failure."""
    body = {
        "model": config.groq_model(),
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(items)},
        ],
    }
    if effort := config.groq_reasoning_effort():
        body["reasoning_effort"] = effort
    with httpx.Client(timeout=config.groq_timeout(), transport=TRANSPORT) as client:
        url = f"{config.groq_base_url()}/chat/completions"
        headers = {"Authorization": f"Bearer {config.groq_api_key()}"}
        response = client.post(url, headers=headers, json=body)
        if response.status_code == 429 and (wait := retry_wait(response)) is not None:
            SLEEP(wait)
            response = client.post(url, headers=headers, json=body)
        response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    answers = json.loads(content)["reasons"]
    wanted = {item["n"] for item in items}
    return {
        answer["n"]: answer["text"].strip()
        for answer in answers
        if isinstance(answer, dict)
        and type(answer.get("n")) is int  # not 1.0, not True: they would match `in wanted`
        and answer["n"] in wanted
        and isinstance(answer.get("text"), str)
        and 0 < len(answer["text"].strip()) <= MAX_TEXT
    }


Rewriter = Callable[[list[dict]], dict[int, str]]


def explain(rows: list[Row], rewrite: Rewriter | None = None) -> list[Reason]:
    """A reason per row, in order. LLM text where it worked, the template everywhere else."""
    drafts = [template(row) for row in rows]
    reasons = [Reason(draft, ReasonSource.TEMPLATE) for draft in drafts]
    if not rows or not config.groq_api_key():
        return reasons  # LLM off (decision 042)
    rewrite = rewrite or ask_groq
    for start in range(0, len(rows), BATCH):
        items = prompt(rows[start : start + BATCH], drafts[start : start + BATCH])
        try:
            texts = rewrite(items)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else ""
            log.warning(
                "LLM rewrite failed, template reasons kept: %s %s", error.__class__.__name__, status
            )
            continue
        for n, text in texts.items():
            if type(n) is int and 1 <= n <= len(items):  # a rewriter is never trusted blindly
                reasons[start + n - 1] = Reason(text, ReasonSource.LLM)
    return reasons
