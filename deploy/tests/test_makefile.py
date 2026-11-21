import re

import yaml

from helm import MAKEFILE, POSTGRES_VALUES

# Constructs that behave differently on Linux, macOS and Windows (Git Bash) - CLAUDE.md,
# portability rule. Each has a portable replacement.
NOT_PORTABLE = {
    "/dev/stdin": "native programs such as kubectl.exe cannot open it; use --from-literal",
    "/dev/fd": "same problem as /dev/stdin",
    "base64 -d": "older macOS wants -D; read Secrets with a kubectl go-template",
    "sed -i": "GNU and BSD sed differ; rewrite files with a tool that is the same everywhere",
    "readlink -f": "not available on macOS",
}


def recipes() -> str:
    return MAKEFILE.read_text(encoding="utf-8")


def test_makefile_uses_only_portable_constructs():
    text = recipes()
    found = {pattern: why for pattern, why in NOT_PORTABLE.items() if pattern in text}
    assert not found, found


def test_make_database_list_matches_the_chart():
    """`make` cannot read YAML, so the list exists twice; both must stay the same."""
    line = re.search(r"^POSTGRES_DBS\s*:=\s*(.+)$", recipes(), re.M)
    assert line, "POSTGRES_DBS is missing in the Makefile"
    chart = yaml.safe_load(POSTGRES_VALUES.read_text(encoding="utf-8"))["databases"]
    assert line.group(1).split() == chart


def test_make_seed_always_sets_the_reset_flag():
    """Helm keeps the values of the last upgrade when none are given: without an explicit flag
    a plain `make seed` would reset all seed passwords again (decision 028)."""
    recipe = recipes().split("\nseed:", 1)[1].split("\n\n", 1)[0]
    assert "--reset-values" in recipe
    assert "--set resetPasswords=$(if $(SEED_PASSWORD),true,false)" in recipe


def test_make_seed_opens_the_history_import_only_while_it_runs():
    """Decision 042: on before the seed Job, off again after it, also when the Job failed."""
    recipe = recipes().split("\nseed:", 1)[1].split("\n\n", 1)[0]
    on = recipe.index("historyImport=true")
    job = recipe.index("helm upgrade --install seed")
    off = recipe.index("historyImport=false")
    assert on < job < off < recipe.index("[ $$status -eq 0 ]")


def test_local_settings_come_from_an_ignored_env_file():
    """Rule 8: .env holds the local password and is never committed; the template has none."""
    text = recipes()
    assert "-include .env" in text  # optional: make works without it
    assert ".env" in (MAKEFILE.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
    template = (MAKEFILE.parent / ".env.example").read_text(encoding="utf-8")
    values = dict(
        line.split("=", 1) for line in template.splitlines() if line and not line.startswith("#")
    )
    assert values["SEED_PASSWORD"] == ""  # a placeholder, never a password
    assert values["GROQ_API_KEY"] == ""  # decision 042: the key lives only in .env and a Secret


def test_groq_key_never_reaches_a_command_line_or_the_output():
    """Decision 042, rule 8: the key goes through a private file that is removed again, and
    no Unix-only path such as /dev/stdin (CLAUDE.md: Windows with Git Bash)."""
    recipe = recipes().split("\nanomaly-secrets:", 1)[1].split("\n\n", 1)[0]
    assert "umask 077" in recipe and "rm -f groq-api-key.txt" in recipe
    assert "--from-literal" not in recipe and "/dev/stdin" not in recipe
    assert 'echo "$$GROQ_API_KEY' not in recipe
    gitignore = (MAKEFILE.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "groq-api-key.txt" in gitignore
