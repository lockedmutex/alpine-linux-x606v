# alpine-x606v

Alpine Linux ARM64 (`3.25.1`, musl + OpenRC) userspace tooling, initramfs source, OpenRC services, and Android boot image packaging for the **Lenovo TB-X606V** (`achilles6_row_call`, MediaTek **MT8768CT** / MT6765).

- **Maintainer:** `lockedmutex`
- **Release:** `v0.1.0`
- **Kernel companion repository:** `linux-x606v-mt8768ct` (`7.3.5-x606v-lockedmutex-v0.1.0`)
- **License:** MIT (see `LICENSE`)

## Contents

- `initramfs/` — POSIX `/bin/sh` `switch_root` + RAM-only USB NCM/ACM rescue initramfs template (`init.in`) and builder script (`build-initramfs.py`).
- `scripts/package-bootimg.py` — Reusable Android boot header v2 packager (`dt_table` `0xd7b7ab1e` wrapper, ARM64 memory-bounds check, RSA-2048 AVB v1.0 footer padded to exact `32 MiB`, `avbtool` + optional `fdtoverlay` validation).
- `scripts/build-rootfs.py` — Parameterized offline Alpine Linux ARM64 rootfs builder (strips debug info from kernel modules, installs OpenRC services, storage guard, USB gadget, hang-safe Wi-Fi scripts).
- `openrc/` — Device-specific OpenRC init scripts and helper binaries/configs (`x606v-storage-guard`, `x606v-usb-net`, `achilles6-wifi`, `achilles6-wifi-start`, `achilles6-cpus`, `x606v-wifi-net`, `sshd`, `chronyd`, `watchdog`, `x606v-wifi-manual.conf`).
- `docs/` — Installation, recovery, and known-limitations documentation.

## Boot Chain Architecture

```text
MediaTek BROM / Preloader
  └─> Stock LK Bootloader (unlocked, orange AVB)
        └─> boot partition (32 MiB: Android v2 header + Image.gz + initramfs + dt_table + AVB footer)
              └─> Linux 7.3.5 (cmdline: bootopt=64S3,32N2,64N2 console=ttyS0,921600n1 panic=10 nr_cpus=4 clk_ignore_unused)
                    ├─> External initramfs (initramfs/init.in, BusyBox + Dropbear rescue)
                    │     ├─> Locks non-root eMMC partitions ro=1 (verifies target by PARTUUID + PARTNAME + size)
                    │     ├─> Mounts persistent EXT4 Alpine root (/newroot)
                    │     └─> switch_root -> /sbin/init (OpenRC)  [on error: RAM-only USB SSH 172.16.42.1]
                    └─> Alpine Linux 3.25.1 OpenRC
                          ├─> sysinit: devfs, dmesg
                          ├─> boot: x606v-storage-guard, modules, hwclock, sysctl, hostname, localmount, bootmisc, syslog, x606v-usb-net
                          └─> default: sshd, chronyd, watchdog, achilles6-wifi, x606v-wifi-net
```

## Exclusions

This repository intentionally contains **no**:

- Private SSH or AVB signing keys (`~/.ssh/*`, `*.pem`)
- Wi-Fi credentials (`wpa_supplicant.conf`) or persisted MAC addresses (`*.mac`)
- Proprietary MediaTek firmware blobs (`WIFI_RAM_CODE_*.bin`, `soc1_0_*.bin`, `*.cfg`)
- Stock partition dumps, NVRAM/calibration data, or device-unique UUIDs/serial numbers

Supply your own SSH public key, AVB RSA-2048 signing key, target `PARTUUID`/`PARTNAME`/`size`, and stock vendor `gen4m` firmware extracted from your own device.
