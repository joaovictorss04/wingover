"""Masking of secrets and personal data.

Used by the logging filter, before anything is persisted, and (when enabled)
before screen text is sent to a cloud model. Patterns favour recall over
precision: a masked false positive is cheap, a leaked key is not.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass


def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = ord(ch) - 48
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def _cpf_ok(digits: str) -> bool:
    if len(digits) != 11 or digits == digits[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(digits[i]) * (n + 1 - i) for i in range(n))
        if (s * 10 % 11) % 10 != int(digits[n]):
            return False
    return True


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern[str]
    validator: object = None  # optional callable(str) -> bool on the digits

    def check(self, match: re.Match[str]) -> bool:
        if self.validator is None:
            return True
        digits = re.sub(r"\D", "", match.group(0))
        return bool(self.validator(digits))  # type: ignore[operator]


RULES: tuple[Rule, ...] = (
    # --- credentials / tokens ---------------------------------------------
    Rule(
        "private_key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    ),
    Rule("openai_key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{20,}\b")),
    Rule("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b")),
    Rule("google_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    Rule("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    Rule("aws_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    Rule("slack_token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    Rule("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b")),
    Rule("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-~+/]{16,}=*")),
    Rule(
        "password_assignment",
        re.compile(r"(?i)\b(pass(?:word|wd)?|senha|pwd|secret|token|api[_-]?key)\b\s*[:=]\s*\S+"),
    ),
    # --- personal data ------------------------------------------------------
    Rule("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    Rule("credit_card", re.compile(r"\b(?:\d[ \-]?){13,19}\b"), _luhn_ok),
    Rule("cpf", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), _cpf_ok),
    Rule("cnpj", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")),
    Rule("iban", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b")),
    Rule("phone_br", re.compile(r"(?<![\d\-])(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[\s\-]?\d{4}(?!\d)")),
    Rule("ipv4", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")),
    Rule("windows_user_path", re.compile(r"(?i)\b[A-Z]:\\Users\\[^\\\s\"']+")),
)


@dataclass
class RedactionResult:
    text: str
    counts: dict[str, int]

    @property
    def changed(self) -> bool:
        return bool(self.counts)


def redact(text: str, rules: Iterable[Rule] = RULES) -> RedactionResult:
    counts: dict[str, int] = {}
    out = text
    for rule in rules:

        def _sub(m: re.Match[str], rule: Rule = rule) -> str:
            if not rule.check(m):
                return m.group(0)
            counts[rule.name] = counts.get(rule.name, 0) + 1
            if rule.name == "password_assignment":
                return f"{m.group(1)}=[REDACTED]"
            if rule.name == "windows_user_path":
                return m.group(0)[:3] + "Users\\[USER]"
            return f"[{rule.name.upper()}]"

        out = rule.pattern.sub(_sub, out)
    return RedactionResult(out, counts)


def redact_text(text: str) -> str:
    return redact(text).text


class RedactingFilter(logging.Filter):
    """Logging filter that masks secrets/PII in every record's message."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        red = redact_text(msg)
        if red != msg:
            record.msg, record.args = red, None
        return True
