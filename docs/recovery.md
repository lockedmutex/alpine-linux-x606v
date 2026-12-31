# Historical recovery guide (v0.1.0)

This guide describes the original images. See [What each image does](images.md)
for the current upgrade image’s rescue behavior.

## Recovery Matrix

| Scenario | Recovery Action |
|---|---|
| Wi-Fi unreachable | Connect USB cable and SSH to `root@172.16.42.1` (CDC NCM gadget is built-in and independent of Wi-Fi). |
| Planned re-flash of `boot` | Run software reboot to bootloader (`SYS_reboot` `RESTART2` `"bootloader"`), then `fastboot flash boot <image>`. **Never** run `fastboot erase boot`. |
| Kernel won't boot to SSH | Hold **Power** (~10 s) to reset, then hold **Vol Down + Power** for fastboot and flash the preserved known-good boot image (`x606v-original-boot.img`). |
| Fastboot unreachable / bootloop | Use `mtkclient` BROM mode (`0e8d:0003`, `kamakiri` DAA bypass) to write **only** `boot` (`mtk.py w boot <image>`), read back to verify exact SHA-256, and `mtk.py reset`. |
| Rootfs mount fails | The initramfs automatically falls back to RAM-only `x606v-rescue` over USB SSH (`172.16.42.1:22`) and `/dev/ttyGS0` with all disks locked `ro=1`. It **never** auto-formats storage. |
| Cmdline rescue override | Boot with `x606v.rescue=1` to force RAM-only rescue mode with all block devices `ro=1`. |

## Protected Partitions

Never flash, erase, or overwrite:

- `preloader` (`mmcblk0boot0` / `mmcblk0boot1`)
- `recovery`
- `lk` / `lk2`
- `dtbo`
- `vbmeta`
- `nvram`, `nvdata`, `protect1`, `protect2`, `proinfo`, `persist`, `otp`

In normal operation, `x606v-storage-guard` enforces `ro=1` on all non-root internal partitions, sets `chmod 0000` on `boot0`/`boot1`, and removes `/dev/mmcblk0` and `/dev/mmcblk0rpmb`.
