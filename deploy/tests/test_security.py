"""Least-privilege checks over every chart in deploy/helm (spec N13, CLAUDE.md rule 8)."""

import pytest

from helm import chart_names, of_kind, pod_spec, render, workloads

CHARTS = chart_names()


@pytest.mark.parametrize("chart", CHARTS)
def test_services_are_reachable_inside_the_cluster_only(chart):
    """No NodePort, no LoadBalancer: outside access goes through the Ingress (step 16)."""
    for service in of_kind(render(chart), "Service"):
        assert service["spec"].get("type", "ClusterIP") == "ClusterIP", service["metadata"]["name"]


@pytest.mark.parametrize("chart", CHARTS)
def test_containers_run_unprivileged(chart):
    for workload in workloads(render(chart)):
        pod = pod_spec(workload)
        for container in pod["containers"]:
            context = container.get("securityContext", {})
            where = f"{chart}/{workload['metadata']['name']}/{container['name']}"
            assert context.get("allowPrivilegeEscalation") is False, where
            assert context.get("capabilities", {}).get("drop") == ["ALL"], where
            non_root = context.get("runAsNonRoot") or pod.get("securityContext", {}).get(
                "runAsNonRoot"
            )
            assert non_root is True, where


@pytest.mark.parametrize("chart", CHARTS)
def test_no_cluster_wide_permissions(chart):
    """A chart may grant a Role in its own namespace, never a ClusterRole."""
    objects = render(chart)
    assert of_kind(objects, "ClusterRole") == []
    assert of_kind(objects, "ClusterRoleBinding") == []


def test_region_scheduler_may_only_read_and_patch_deployments():
    """Spec N13: the scheduler moves workloads and can do nothing else."""
    objects = render("region-scheduler")
    (role,) = of_kind(objects, "Role")
    assert role["rules"] == [
        {"apiGroups": ["apps"], "resources": ["deployments"], "verbs": ["get", "list", "patch"]}
    ]
    (binding,) = of_kind(objects, "RoleBinding")
    (account,) = of_kind(objects, "ServiceAccount")
    assert binding["roleRef"]["name"] == role["metadata"]["name"]
    assert [s["name"] for s in binding["subjects"]] == [account["metadata"]["name"]]
