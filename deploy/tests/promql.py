"""Tiny PromQL helper: which metric names does an expression read?"""

import re

KEYWORDS = {
    "by",
    "without",
    "on",
    "ignoring",
    "group_left",
    "group_right",
    "bool",
    "and",
    "or",
    "unless",
    "offset",
}
FUNCTIONS = {
    "sum",
    "max",
    "min",
    "avg",
    "count",
    "rate",
    "increase",
    "label_replace",
    "scalar",
    "vector",
    "topk",
    "bottomk",
    "clamp_max",
    "clamp_min",
    "changes",
    "round",
    "max_over_time",
    "last_over_time",
    "abs",
}


def metrics_in(expr: str) -> set[str]:
    e = re.sub(r'"[^"]*"', '""', expr)  # string literals
    e = re.sub(r"\{[^}]*\}", "", e)  # label matchers
    e = re.sub(r"\b(?:by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", " ", e)
    e = re.sub(r"\[[^\]]*\]", "", e)  # ranges
    names = set(re.findall(r"(?<![\w:.])[a-zA-Z_:][a-zA-Z0-9_:]*", e))
    return names - KEYWORDS - FUNCTIONS
