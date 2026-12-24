---
name: aec-linux-diagnostics
description: Use when diagnosing Linux services, boot, desktop, storage or resource pressure on a specific host.
---

# Linux Diagnostics

## Activation conditions
Use for Linux host symptoms, including Pop!_OS, systemd units, desktop hangs, memory pressure and slow I/O. A Linux target alone is insufficient.

## Required inputs
Identify the symptom, time window, affected user or service, workload, distribution and kernel. Ask for a reproducible action if the symptom is unclear.

## Scope
Start read-only. Separate host, container, user session and application. Confirm the init system, desktop and package manager before using their tools.

## Procedure
1. Read /etc/os-release and run uname -r. Compare the failing session with a working one. Check whether the issue follows a kernel, driver or package change.
2. For a systemd unit, inspect systemctl show UNIT -p ActiveState -p SubState -p Result. Use journalctl -b -u UNIT --since TIME -n 50 --no-pager. For a user unit use systemctl --user and journalctl --user -u UNIT. Replace placeholders with verified values. Redact secrets and personal paths.
3. For slowness, compare /proc/pressure/{cpu,memory,io} during idle and the same workload. Check available memory, swap, disk capacity and inodes. PSI measures stalled time. Correlate sustained pressure with the affected process or cgroup before attributing a cause.
4. For display, audio or suspend, identify the session type, GPU or audio backend and relevant user service. On Pop!_OS distinguish COSMIC from GNOME and check the actual bootloader before proposing recovery.
5. Propose one reversible change with its rollback. Obtain approval for host changes. Repeat the same workload and compare symptoms and measurements.

## Expected outputs
Give the affected layer, evidence, probable cause, smallest repair, rollback and before/after results.

## Quality criteria and verification
Compare equivalent workloads and verify the original symptom. Check adjacent services and report inconclusive observations.

## Failure handling
If tools, logs or access are unavailable, use narrower readable evidence. Never infer failure from missing metrics or recommend broad cleanup, blanket permissions or kernel tuning from a single sample.

## Context loading restrictions
Keep only relevant counters, timestamps and short redacted excerpts. Consult the kernel PSI documentation and the installed service manager manual when needed.
