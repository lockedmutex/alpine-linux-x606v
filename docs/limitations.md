# Kernel notes from the original bring-up

## Userspace requirements for v0.3.0

The v0.3.0 kernel source changes the Lenovo DTB to keep VMODEM enabled
after regulator cleanup. Install modules for
`7.3.5-lockedmutex-v0.3.0`. Check the pinned kernel commit and DTB
when identifying this update. After 35 seconds of uptime, verify that
`/sys/class/devfreq/10012000.dvfsrc:dram/trans_stat` shows increasing
transitions under intermittent load and that `wait_timeouts` and
`idle_timeouts` in `/sys/bus/platform/devices/10012000.dvfsrc/` stay zero.

- Keep `maxcpus=4 clk_ignore_unused` in the boot image and use an OpenRC
  service to bring CPUs 4–7 online sequentially after boot. Keep a way to
  disable secondary CPU activation for recovery.
- Install the new kernel's matching modules and run `depmod` for its
  release before rebooting. Leave the recovery kernel's modules installed.
- Scope the storage guard to internal eMMC. Do not apply its read-only
  policy to the external microSD device.
- Keep charge limiting enabled and verify that the configured thresholds
  and temperature inputs work with the kernel's software JEITA policy.
- Start the headless services after their dependencies are ready. For a
  tunneled server, check DNS readiness before starting the tunnel and
  confirm both the local service and tunnel process after boot.

- **Four active CPU cores (`nr_cpus=4`):** Cluster 1 (`cpu4–cpu7`) hangs during early boot (`spmc: power on core 1.0/1.1` never emits `psci: core 1:x ON`), triggering a hardware watchdog reset at `~23.3 s`.
- **`clk_ignore_unused` required:** Gating unused clocks at `0.89 s` triggers a `~60 s` BL31/WDT reset loop.
- **External microSD enumeration failure (`11240000.mmc`):** Card-detect probes but enumeration fails (`cmd=8/55 error=0x2`); check `cd-gpios` polarity, `vmch`/`vmc` regulators, and `pinctrl`/`sd-uhs-*` settings.
- **DVFSRC DRAM OPP transition timeouts (`10012000.dvfsrc`):** Non-fatal `timeout! target OPP: 3/5` warnings observed during dynamic frequency scaling (`+2,556` additional timeouts during the 30-minute Stage 2d soak test).
- **Headless operation only:** Display panel, touchscreen, GPU (`pvrsrvkm`), audio, Bluetooth, GPS, and LTE modem are omitted/disabled; LK `OVL0`/`OVL0_2L`/`RDMA0` DMA is quiesced on probe and `SGM37604A` backlight boots at `brightness=0`.
- **Wi-Fi NVRAM warnings:** `gen4m` logs benign missing-NVRAM messages without Android `nvram_daemon`; `x606v-wifi-net` assigns a persisted locally-administered unicast MAC (`/etc/x606v-wlan.mac`).
- **Power management validation incomplete:** Extended 24 h / 72 h continuous-power burn-in, thermal monitoring, and battery longevity verification on worn cells remain pending.
- **Boot image `v0.1.0` untested on hardware:** The rebuilt `7.3.5-x606v-lockedmutex-v0.1.0` image has not yet been flashed or booted on the tablet.
