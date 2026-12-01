# 008. Estimate energy from CPU usage instead of Kepler

- Status: Accepted; the energy of the AI scan is also measured with CodeCarbon by [047](047-codecarbon-for-the-ai-scan.md)
- Date: 2026-10-20

## Context

We want gCO2 per workload. Kepler (CNCF) measures power via RAPL/hwmon, but k3d on
Docker Desktop / WSL2 has no access to RAPL. Kepler then only offers a `fake` meter,
and its model-based estimator is currently unsupported (2026-10).

## Decision

Estimate energy with a transparent formula, computed by Prometheus recording rules:

```
power_W(pod)  = cpu_cores_used(pod) * WATTS_PER_CORE + memory_GB(pod) * WATTS_PER_GB
gCO2_per_hour = power_W / 1000 * carbon_intensity(region of the pod's node)
```

Coefficients (Cloud Carbon Footprint style averages):

- `WATTS_PER_CORE = 3.5` (upper end of the CCF per-vCPU range, to include overhead)
- `WATTS_PER_GB = 0.392`

Inputs:

- CPU: cAdvisor `container_cpu_usage_seconds_total`
- Memory: `container_memory_working_set_bytes`
- Region of a pod: `kube_pod_info{node}` joined with `kube_node_labels{label_region}`
- Intensity: `region_carbon_gco2_kwh{region}` from the carbon-service

## Why

- Works on any machine, no kernel access needed.
- Every number in the dashboard can be explained with one formula.
- Same approach Cloud Carbon Footprint uses for cloud estimates.

## Trade-offs

- Estimates, not measurements. Labeled "estimated" in the dashboard.
- Kepler can be added later as an optional chart on real hardware; the dashboard
  would then compare measured vs. estimated.
