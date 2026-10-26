import re
import shutil
import subprocess
import time
import uuid

import pytest
import yaml

from helm import (
    POSTGRES_VALUES,
    of_kind,
    pod_spec,
    render,
    secret_like_keys,
)


@pytest.fixture(scope="module")
def values() -> dict:
    return yaml.safe_load(POSTGRES_VALUES.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render("postgres")


def statefulset(objects) -> dict:
    (sts,) = of_kind(objects, "StatefulSet")
    return sts


def init_job(objects) -> dict:
    (job,) = of_kind(objects, "Job")
    return job


def secret_refs(workload: dict) -> set[str]:
    """Names of all Secrets a workload reads through secretKeyRef."""
    refs = set()
    for container in pod_spec(workload)["containers"]:
        for env in container.get("env", []):
            ref = env.get("valueFrom", {}).get("secretKeyRef")
            if ref:
                refs.add(ref["name"])
    return refs


def test_database_names_are_plain(values):
    """Names become roles, Secret names and env variable names."""
    assert values["databases"]
    assert all(re.fullmatch(r"[a-z][a-z0-9]*", name) for name in values["databases"])


def test_no_password_in_the_repo(values, objects):
    """CLAUDE.md rule 8: passwords come from Secrets created by `make postgres-up`."""
    assert list(secret_like_keys(values)) == []
    assert of_kind(objects, "Secret") == []


def test_each_database_reads_only_its_own_secret(values, objects):
    expected = {f"postgres-{name}" for name in values["databases"]} | {"postgres-admin"}
    assert secret_refs(init_job(objects)) == expected
    # the server itself needs only the admin password
    assert secret_refs(statefulset(objects)) == {"postgres-admin"}


def test_init_script_is_idempotent_and_closes_public_access(values, objects):
    script = pod_spec(init_job(objects))["containers"][0]["command"][2]
    assert "ON_ERROR_STOP=1" in script
    for name in values["databases"]:
        assert f"-v db={name} " in script
        assert f"PW_{name.upper()}" in script
    assert script.count("REVOKE ALL ON DATABASE %I FROM PUBLIC") == len(values["databases"])
    assert script.count("WHERE NOT EXISTS (SELECT FROM pg_roles") == len(values["databases"])
    assert script.count("WHERE NOT EXISTS (SELECT FROM pg_database") == len(values["databases"])


def test_database_is_stateful_pinned_and_never_moves(objects):
    sts = statefulset(objects)
    assert "carbon-aware" not in sts["metadata"].get("labels", {})  # rule 5
    assert pod_spec(sts)["nodeSelector"] == {"role": "platform"}
    claim = sts["spec"]["volumeClaimTemplates"][0]["spec"]
    assert claim["resources"]["requests"]["storage"] == "2Gi"


def test_pods_run_unprivileged(objects):
    for workload in (statefulset(objects), init_job(objects)):
        pod = pod_spec(workload)
        assert pod["securityContext"]["runAsNonRoot"] is True
        for container in pod["containers"]:
            context = container["securityContext"]
            assert context["allowPrivilegeEscalation"] is False
            assert context["capabilities"]["drop"] == ["ALL"]


# --- the real thing: roles against a real PostgreSQL ---------------------------------------

ADMIN_PASSWORD = "admin-pw"


def docker(*args: str, stdin: str | None = None, check: bool = True):
    # Bytes in and out: in text mode Windows turns "\n" into "\r\n", and `sh -s` then
    # fails on the CRLF script ("set: illegal option -"). CLAUDE.md portability rule.
    done = subprocess.run(
        ["docker", *args],
        input=stdin.encode("utf-8") if stdin is not None else None,
        capture_output=True,
        check=check,
    )
    return subprocess.CompletedProcess(
        done.args,
        done.returncode,
        done.stdout.decode("utf-8", errors="replace"),
        done.stderr.decode("utf-8", errors="replace"),
    )


@pytest.fixture(scope="module")
def database(values):
    """A throwaway PostgreSQL (same image tag as the chart) in Docker."""
    if not shutil.which("docker"):
        pytest.fail("Docker not found: the isolation test needs it (CLAUDE.md testing rules)")
    name = f"deploy-tests-pg-{uuid.uuid4().hex[:8]}"
    image = f"{values['image']['repository']}:{values['image']['tag']}"
    docker("run", "-d", "--rm", "--name", name, "-e", f"POSTGRES_PASSWORD={ADMIN_PASSWORD}", image)
    try:
        for _ in range(90):  # the server restarts once while initialising
            ready = docker(
                "exec",
                "-e",
                f"PGPASSWORD={ADMIN_PASSWORD}",
                name,
                "psql",
                "-h",
                "127.0.0.1",
                "-U",
                "postgres",
                "-tAc",
                "select 1",
                check=False,
            )
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            pytest.fail("PostgreSQL did not start in time")
        yield name
    finally:
        docker("rm", "-f", name, check=False)


def run_init_script(container: str, objects: list[dict], values: dict, passwords: dict[str, str]):
    """Run the init script of the chart exactly as the Job would, against `container`."""
    script = pod_spec(init_job(objects))["containers"][0]["command"][2]
    env = ["-e", "PGHOST=127.0.0.1", "-e", "PGUSER=postgres", "-e", f"PGPASSWORD={ADMIN_PASSWORD}"]
    for name in values["databases"]:
        env += ["-e", f"PW_{name.upper()}={passwords[name]}"]
    return docker("exec", "-i", *env, container, "sh", "-s", stdin=script, check=False)


def connect(container: str, role: str, password: str, database: str):
    """Log in like a service does: over the container's own address, not loopback.

    The official image trusts 127.0.0.1 without a password (initdb default); other
    addresses use scram-sha-256, which is what the services meet through the Service.
    """
    address = docker("exec", container, "hostname", "-i").stdout.split()[0]
    return docker(
        "exec",
        "-e",
        f"PGPASSWORD={password}",
        container,
        "psql",
        "-h",
        address,
        "-U",
        role,
        "-d",
        database,
        "-tAc",
        "select 'ok'",
        check=False,
    )


def test_each_role_reaches_only_its_own_database(database, values, objects):
    names = values["databases"]
    passwords = {name: f"pw-{name}-1" for name in names}

    first = run_init_script(database, objects, values, passwords)
    assert first.returncode == 0, first.stdout + first.stderr

    for role in names:
        for target in names:
            result = connect(database, role, passwords[role], target)
            if role == target:
                assert result.stdout.strip() == "ok", result.stderr
            else:
                assert result.returncode != 0
                assert "permission denied" in result.stderr, result.stderr


def test_init_script_can_run_again_and_applies_a_new_password(database, values, objects):
    names = values["databases"]
    old = {name: f"pw-{name}-1" for name in names}
    new = {name: f"pw-{name}-2" for name in names}

    again = run_init_script(database, objects, values, new)
    assert again.returncode == 0, again.stdout + again.stderr

    for name in names:
        assert connect(database, name, new[name], name).stdout.strip() == "ok"
        assert connect(database, name, old[name], name).returncode != 0  # old password is gone


def test_docker_helper_sends_the_script_as_bytes(monkeypatch):
    """Linux cannot show the Windows CRLF problem, so pin the cause: input must be bytes."""
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(command, 0, b"out", b"err")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = docker("exec", "x", stdin="set -eu\nexit 0\n")

    assert seen["input"] == b"set -eu\nexit 0\n"  # bytes, no "\r" added
    assert "text" not in seen and "universal_newlines" not in seen
    assert (result.stdout, result.stderr) == ("out", "err")
