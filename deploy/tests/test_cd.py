"""CD (decision 044): the workflow and `make release` deploy CI's image, safely."""

import re

import yaml

from helm import CHARTS_DIR, DEPLOY, MAKEFILE

ROOT = DEPLOY.parent
CD = ROOT / ".github" / "workflows" / "cd.yml"


def workflow() -> dict:
    data = yaml.safe_load(CD.read_text(encoding="utf-8"))
    data["on"] = data.pop(True, data.get("on"))  # YAML 1.1 reads the key `on` as True
    return data


def recipe(target: str) -> str:
    text = MAKEFILE.read_text(encoding="utf-8")
    return text.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]


def test_cd_never_runs_for_a_pull_request():
    """A self-hosted runner runs workflow code on the PC: only main, after CI, or by hand."""
    on = workflow()["on"]
    assert set(on) == {"workflow_run", "workflow_dispatch"}
    assert on["workflow_run"] == {"workflows": ["CI"], "types": ["completed"], "branches": ["main"]}
    condition = workflow()["jobs"]["deploy"]["if"]
    assert "conclusion == 'success'" in condition
    assert "workflow_run.event == 'push'" in condition


def test_cd_runs_on_the_cluster_pc_with_read_only_rights():
    data = workflow()
    assert data["permissions"] == {"contents": "read", "packages": "read"}
    job = data["jobs"]["deploy"]
    assert job["runs-on"] == ["self-hosted", "k3d"]
    assert "permissions" not in job  # no job widens the rights
    assert data["concurrency"] == {"group": "cd", "cancel-in-progress": False}


def test_cd_deploys_the_commit_ci_built():
    job = workflow()["jobs"]["deploy"]
    assert job["env"]["SHA"] == "${{ github.event.workflow_run.head_sha || github.sha }}"
    checkout = job["steps"][0]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["ref"] == "${{ env.SHA }}"
    assert any('make release-all SHA="$SHA"' in step.get("run", "") for step in job["steps"])


def test_release_pulls_and_never_builds():
    """The image CI tested, by commit SHA; no build on the runner, no pull secret."""
    text = recipe("release")
    assert "docker build" not in text
    assert "docker pull $(REGISTRY)/$(SERVICE):$(SHA)" in text
    assert "k3d image import $(REGISTRY)/$(SERVICE):$(SHA)" in text
    assert "--set image.repository=$(REGISTRY)/$(SERVICE) --set image.tag=$(SHA)" in text
    assert "--atomic" in text  # a failed rollout puts the old release back
    assert "--reset-then-reuse-values" in text  # keeps DEMO=1 and other chosen values
    assert 'if [ -z "$(SHA)" ]' in text  # never the dev tag by accident


def test_registry_is_where_ci_pushes():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pushed = re.search(r"IMAGE: (\S+)/\$\{\{ matrix\.service \}\}", ci).group(1)
    line = re.search(r"^REGISTRY\s*:=\s*(\S+)$", MAKEFILE.read_text(encoding="utf-8"), re.M)
    assert line and line.group(1) == pushed


def test_every_service_with_an_image_and_a_chart_is_released():
    """SERVICES drives make up and CD: a new service cannot be forgotten."""
    line = re.search(r"^SERVICES\s*:=\s*(.+)$", MAKEFILE.read_text(encoding="utf-8"), re.M)
    services = line.group(1).split()
    built = {
        d.name
        for d in (ROOT / "services").iterdir()
        if (d / "Dockerfile").exists() and (CHARTS_DIR / d.name).is_dir()
    }
    assert sorted(services) == sorted(built)
    assert len(services) == len(set(services))
    all_recipe = recipe("release-all")
    assert "$(SERVICES)" in all_recipe
    assert "gateway-up" in all_recipe and "dashboard-up" in all_recipe
