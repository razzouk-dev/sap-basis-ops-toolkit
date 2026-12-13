# SAP Linux Preflight

*Generated 2026-12-13T19:23:27+00:00 on `vm` with sapbasis 1.1.0 - overall status: **CRITICAL***

| Status | Check | Finding | Recommendation | Reference |
|---|---|---|---|---|
| CRITICAL | uuidd | uuidd is not running - SAP GUID generation would be unsafe | Install package 'uuidd' and run 'systemctl enable --now uuidd.socket'. | SAP Note 1391070 |
| WARNING | os | Ubuntu 24.04.5 LTS (ID=ubuntu) is not SLES/SLES for SAP/RHEL - not supported for productive SAP | Use only for lab/training. Productive systems need SLES for SAP or RHEL for SAP. | SAP Note 2369910 |
| WARNING | ram | 7.8 GB RAM (minimum 16 GB for this profile) | Size the host with SAP Quick Sizer / sizing guide. |  |
| WARNING | swap | Swap 0.0 GB, recommended 15.7 GB for 7.8 GB RAM | Add a swap partition/file (mkswap, swapon, /etc/fstab). | SAP Note 1597355 |
| WARNING | sysctl | vm.max_map_count = 65530 (minimum 2147483647) | Set in /etc/sysctl.d/sap.conf (or via saptune / tuned 'sap-netweaver' profile) and run 'sysctl --system'. | SAP Notes 2578899 / 2772999 / 3108316 |
| WARNING | sysctl | kernel.shmmni = 4096 (minimum 32768) | Set in /etc/sysctl.d/sap.conf (or via saptune / tuned 'sap-netweaver' profile) and run 'sysctl --system'. | SAP Notes 2578899 / 2772999 / 3108316 |
| WARNING | limits | No 'nofile' limit for @sapsys configured | Create /etc/security/limits.d/99-sap.conf with '@sapsys hard nofile 65536' and soft accordingly. | SAP Notes 2772999 / 3108316 |
| WARNING | name_resolution | vm resolves to 127.0.0.1 | Hostname must resolve to the real (non-loopback) IP in /etc/hosts and DNS. | SAP Note 611361 |
| UNKNOWN | time_sync | Cannot determine NTP status (no systemd/timedatectl) |  |  |
| OK | cpu | 2 CPU cores (minimum 2) |  |  |
| OK | sysctl | kernel.sem = 32000	1024000000	500	32000 (minimum 1250 256000 100 8192) |  | SAP Notes 2578899 / 2772999 / 3108316 |
| OK | sysctl | kernel.shmall = 18446744073692774399 (minimum 1152921504606846720) |  | SAP Notes 2578899 / 2772999 / 3108316 |
| OK | sysctl | kernel.shmmax = 18446744073692774399 (minimum 18446744073692774399) |  | SAP Notes 2578899 / 2772999 / 3108316 |
| OK | hostname | Short hostname 'vm' (2 chars, max 13, allowed: letters, digits, '-'; no leading digit) |  | SAP Note 611361 |
| OK | filesystem | /usr/sap: 59.6 GB free (minimum 20 GB) (/usr/sap does not exist yet, measured on /usr) |  |  |
| OK | filesystem | /sapmnt: 59.6 GB free (minimum 10 GB) (/sapmnt does not exist yet, measured on /) |  |  |
| OK | filesystem | /tmp: 59.6 GB free (minimum 5 GB) |  |  |
| OK | ports | All SAP ports for instance 00 are free: [3200, 3300, 3600, 50013, 50014, 8000, 44300] |  |  |
| OK | kernel | Kernel 6.18.44-fc-v1607 (x86_64) |  |  |
