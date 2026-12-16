#!/usr/bin/env python3
"""Builds the "Cloud VMs" Grafana dashboard (uid cloud-vms), card t446 (owner 2026-12-12).

    python3 /docker/monitoring/dashboards-src/cloud_vms.py

writes /docker/monitoring/grafana/provisioning/dashboards/cloud-vms.json (Grafana picks it up within 10 s).

Data: VictoriaMetrics scrapes node-exporter on each VM's Tailscale IP (victoriametrics/scrape.yml):
  job cloud-oracle  oci-amd1, [[private:SERVICE_7]], oci-arm (A1 2 OCPU / 12 GB, 16 Dec)   every 60 s   CPU, memory, disk, network, load, boot time
  job cloud-gcp     gcp-micro            every 5 min  CPU, memory, disk only (Google free egress is 1 GB/month;
                                                      owner cap 100 MB for this, measured ~31 MB/month)
Oracle reclaims an idle Always Free VM when, over 7 days, CPU p95 and network both stay under 20% (memory too,
A1 only). E2.1.Micro network is 480 Mbit/s, so 20% = 96 Mbit/s; A1 gets 1 Gbit/s per OCPU, so oci-arm = 2 Gbit/s.
CPU uses MetricsQL rate() with no window: VictoriaMetrics sets it to max(step, scrape interval), so the
5-minute Google series still draws at short steps.
Alerts already cover these hosts through the generic rules (ScrapeTargetDown, RootDiskLow, MemoryLow, SwapHigh).
"""
import json
import os
from pathlib import Path

OUT = Path(os.environ.get("DASH_OUT_DIR", "/docker/monitoring/grafana/provisioning/dashboards")) / "cloud-vms.json"
DS = {"type": "prometheus", "uid": "PBFA97CFB590B2093"}
SEL = 'job=~"cloud-.*"'
ORA = 'job="cloud-oracle"'
NIC = 'device=~"ens.*|enp.*|eth.*"'
CPU = f'100 * (1 - avg by (instance) (rate(node_cpu_seconds_total{{mode="idle",{SEL}}})))'
STEAL = f'100 * avg by (instance) (rate(node_cpu_seconds_total{{mode="steal",{SEL}}}))'
MEM = f'100 * (1 - node_memory_MemAvailable_bytes{{{SEL}}} / node_memory_MemTotal_bytes{{{SEL}}})'
SWAP = f'node_memory_SwapTotal_bytes{{{SEL}}} - node_memory_SwapFree_bytes{{{SEL}}}'
DISK = (f'100 * (1 - node_filesystem_avail_bytes{{mountpoint="/",{SEL}}} '
        f'/ node_filesystem_size_bytes{{mountpoint="/",{SEL}}})')
P95 = (f'quantile_over_time(0.95, (100 * (1 - avg by (instance) '
       f'(rate(node_cpu_seconds_total{{mode="idle",{ORA}}}[5m]))))[7d:5m])')
NETBITS = (f'max by (instance) (8 * (rate(node_network_transmit_bytes_total{{{NIC},{ORA}}}[5m]) '
           f'+ rate(node_network_receive_bytes_total{{{NIC},{ORA}}}[5m])))')
# Share of each shape's line rate: E2.1.Micro 480 Mbit/s, A1 2 OCPU 2 Gbit/s.
NET95 = (f'quantile_over_time(0.95, (100 * ({NETBITS} / 480e6 and on(instance) node_boot_time_seconds{{instance=~"oci-amd.*"}} '
         f'or {NETBITS} / 2e9 and on(instance) node_boot_time_seconds{{instance="oci-arm"}}))[7d:5m])')
MEM95 = f'quantile_over_time(0.95, (100 * (1 - node_memory_MemAvailable_bytes{{instance="oci-arm"}} / node_memory_MemTotal_bytes{{instance="oci-arm"}}))[7d:5m])'

_ids = iter(range(1, 1000))
panels = []
y = 0


def place(panel, x, w, h):
    panel["id"] = next(_ids)
    panel["gridPos"] = {"x": x, "y": y, "w": w, "h": h}
    panel["datasource"] = DS
    panels.append(panel)
    return panel


def row(title):
    global y
    panels.append({"type": "row", "id": next(_ids), "title": title, "collapsed": False,
                   "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []})
    y += 1


def target(expr, legend="{{instance}}", instant=False):
    t = {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": "A"}
    if instant:
        t.update(instant=True, range=False)
    return t


def stat(title, expr, unit, steps, desc="", mappings=None, decimals=None):
    d = {"unit": unit, "thresholds": {"mode": "absolute", "steps": steps}, "color": {"mode": "thresholds"}}
    if mappings:
        d["mappings"] = mappings
    if decimals is not None:
        d["decimals"] = decimals
    return {"type": "stat", "title": title, "description": desc, "targets": [target(expr, instant=True)],
            "fieldConfig": {"defaults": d, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "colorMode": "background", "graphMode": "none", "textMode": "value_and_name",
                        "justifyMode": "center", "orientation": "horizontal"}}


def series(title, targets, unit, desc="", maxv=None, stack=False):
    d = {"unit": unit, "custom": {"lineWidth": 2, "fillOpacity": 10, "spanNulls": 600000,
                                  "stacking": {"mode": "normal" if stack else "none"}}}
    if maxv is not None:
        d["max"] = maxv
        d["min"] = 0
    for i, t in enumerate(targets):
        t["refId"] = chr(65 + i)
    return {"type": "timeseries", "title": title, "description": desc, "targets": targets,
            "fieldConfig": {"defaults": d, "overrides": []},
            "options": {"legend": {"displayMode": "list", "placement": "bottom"},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


GOOD, WARN, BAD = "green", "orange", "red"

row("Now")
place(stat("Reachable", f'up{{{SEL}}}', "none", [{"color": BAD, "value": None}, {"color": GOOD, "value": 1}],
           "Last scrape over Tailscale answered. Google is read every 5 minutes, Oracle every minute.",
           mappings=[{"type": "value", "options": {"0": {"text": "Down"}, "1": {"text": "Up"}}}]), 0, 6, 5)
place(stat("CPU busy", CPU.replace("}))", "}[15m]))"), "percent",
           [{"color": GOOD, "value": None}, {"color": WARN, "value": 70}, {"color": BAD, "value": 90}],
           "Average over the last 15 minutes."), 6, 6, 5)
place(stat("Memory used", MEM, "percent",
           [{"color": GOOD, "value": None}, {"color": WARN, "value": 80}, {"color": BAD, "value": 93}],
           "1 - MemAvailable / MemTotal. The micros and gcp-micro have about 1 GB, oci-arm 12 GB."), 12, 6, 5)
place(stat("Disk used (/)", DISK, "percent",
           [{"color": GOOD, "value": None}, {"color": WARN, "value": 80}, {"color": BAD, "value": 90}],
           "Root filesystem. Oracle micros 48 GB each, oci-arm 96 GB, Google 30 GB."), 18, 6, 5)
y += 5
place(stat("Up for", f'time() - node_boot_time_seconds{{{ORA}}}', "s", [{"color": "blue", "value": None}],
           "Time since the last boot (Oracle only; the Google VM sends no boot time to save traffic)."), 0, 6, 4)
place(stat("Oracle reclaim check: CPU p95, 7 days", P95, "percent",
           [{"color": WARN, "value": None}, {"color": GOOD, "value": 20}],
           "Oracle reclaims an idle Always Free VM if, over 7 days, CPU p95 AND network p95 both stay under 20%. "
           "Orange = under 20% (at risk if network is also under). Covers only the days since 2026-12-12 "
           "(oci-arm since 2026-12-16).",
           decimals=1), 6, 6, 4)
place(stat("Oracle reclaim check: network p95, 7 days", NET95, "percent",
           [{"color": WARN, "value": None}, {"color": GOOD, "value": 20}],
           "In + out on the main NIC as a share of the line rate: 480 Mbit/s for the E2.1.Micros, 2 Gbit/s for "
           "oci-arm (A1, 2 OCPU). Orange = under 20%.",
           decimals=2), 12, 6, 4)
place(stat("Oracle reclaim check: memory p95, 7 days (A1)", MEM95, "percent",
           [{"color": WARN, "value": None}, {"color": GOOD, "value": 20}],
           "A1 VMs count as idle only if memory p95 is also under 20% (with CPU and network). oci-arm only. "
           "Orange = under 20%.",
           decimals=1), 18, 6, 4)
y += 4

row("History")
place(series("CPU busy", [target(CPU)], "percent", "100% = both vCPUs busy.", maxv=100), 0, 12, 8)
place(series("CPU stolen by the host", [target(STEAL)], "percent",
             "Time the cloud gave to other tenants; high steal means the shared core is throttled.", maxv=100), 12, 12, 8)
y += 8
place(series("Memory used", [target(MEM)], "percent", "", maxv=100), 0, 12, 8)
place(series("Swap used", [target(SWAP)], "bytes", "Only the Google VM has swap (1 GB)."), 12, 12, 8)
y += 8
place(series("Disk used (/)", [target(DISK)], "percent", "", maxv=100), 0, 8, 8)
place(series("Oracle network", [
    target(f'8 * rate(node_network_transmit_bytes_total{{{NIC},{ORA}}}[$__rate_interval])', "{{instance}} out"),
    target(f'8 * rate(node_network_receive_bytes_total{{{NIC},{ORA}}}[$__rate_interval])', "{{instance}} in"),
], "bps", "Main NIC, bits per second. oci-arm carries the Jellyfin door (from 16 Dec), oci-amd1 the exit node."), 8, 8, 8)
place(series("Load (1 min)", [target(f'node_load1{{{ORA}}}')], "short", "Oracle only. 2 vCPUs each (oci-arm: 2 OCPU = 2 cores)."), 16, 8, 8)
y += 8

# The public sites (7xjobs.com, 7xResume, [[private:DOMAIN]]) and their databases run on oci-arm since 16 Dec 2026, with no
# CPU or memory caps (owner); cAdvisor there is scraped as job cadvisor-oci-arm (the lab's My Lab panels use job cadvisor).
ARMC = 'job="cadvisor-oci-arm", name=~".+"'
row("oci-arm containers (the public sites)")
place(series("CPU per container", [target(f'sum by (name) (rate(container_cpu_usage_seconds_total{{{ARMC}}}[$__rate_interval])) * 100', "{{name}}")],
             "percent", "100% = one core; oci-arm has 2. The Jellyfin door (host nginx) is not a container: see CPU busy.",
             stack=True), 0, 12, 9)
place(series("Memory per container", [target(f'sum by (name) (container_memory_working_set_bytes{{{ARMC}}})', "{{name}}")],
             "bytes", "Working set. oci-arm has 12 GB; no container has a cap.", stack=True), 12, 12, 9)
y += 9

dash = {"uid": "cloud-vms", "title": "Cloud VMs", "tags": ["homelab", "cloud"], "timezone": "browser",
        "schemaVersion": 41, "refresh": "5m", "time": {"from": "now-24h", "to": "now"},
        "editable": True, "graphTooltip": 1, "panels": panels, "templating": {"list": []}, "annotations": {"list": []}}
OUT.write_text(json.dumps(dash, indent=2) + "\n")
print(f"wrote {OUT} ({len(panels)} panels)")
