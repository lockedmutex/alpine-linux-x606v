# Known Limitations — `v0.1.0`

- **Four active CPU cores (`nr_cpus=4`):** Cluster 1 (`cpu4–cpu7`) hangs during early boot (`spmc: power on core 1.0/1.1` never emits `psci: core 1:x ON`), triggering a hardware watchdog reset at `~23.3 s`.
- **`clk_ignore_unused` required:** Gating unused clocks at `0.89 s` triggers a `~60 s` BL31/WDT reset loop.
- **External microSD enumeration failure (`11240000.mmc`):** Card-detect probes but enumeration fails (`cmd=8/55 error=0x2`); check `cd-gpios` polarity, `vmch`/`vmc` regulators, and `pinctrl`/`sd-uhs-*` settings.
- **DVFSRC DRAM OPP transition timeouts (`10012000.dvfsrc`):** Non-fatal `timeout! target OPP: 3/5` warnings observed during dynamic frequency scaling (`+2,556` additional timeouts during the 30-minute Stage 2d soak test).
- **Headless operation only:** Display panel, touchscreen, GPU (`pvrsrvkm`), audio, Bluetooth, GPS, and LTE modem are omitted/disabled; LK `OVL0`/`OVL0_2L`/`RDMA0` DMA is quiesced on probe and `SGM37604A` backlight boots at `brightness=0`.
- **Wi-Fi NVRAM warnings:** `gen4m` logs benign missing-NVRAM messages without Android `nvram_daemon`; `x606v-wifi-net` assigns a persisted locally-administered unicast MAC (`/etc/x606v-wlan.mac`).
- **Power management validation incomplete:** Extended 24 h / 72 h continuous-power burn-in, thermal monitoring, and battery longevity verification on worn cells remain pending.
- **Boot image `v0.1.0` untested on hardware:** The rebuilt `7.3.5-x606v-lockedmutex-v0.1.0` image has not yet been flashed or booted on the tablet.
