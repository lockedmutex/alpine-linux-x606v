# Historical installation guide (v0.1.0)

These instructions describe the earlier manual build. For the current
upgrade builder, see [Build a kernel upgrade](build.md).

## Prerequisites

- Unlocked Lenovo TB-X606V (`achilles6_row_call`, `lks=0`, non-A/B `slot-count: 0`).
- Full read-only stock partition backup (including `boot.img`, `recovery.img`, `dtbo.img`, `vbmeta.img`, `lk`/`lk2`, `nvram`/`nvdata`, `mmcblk0boot0`/`boot1`).
- Host workstation with `clang`, `ld.lld`, `llvm-strip`, `mkdtboimg`, `avbtool`, `fdtoverlay`, `dtc`, `python3`, `cpio`, `gzip`, `fastboot`, and `mtkclient` (for BROM emergency recovery).
- Your own Ed25519 SSH key pair and local RSA-2048 AVB signing key (`openssl genrsa -out x606v-avb-rsa2048.pem 2048`).
- Your own device's target root partition `PARTUUID`, `PARTNAME`, and exact sector count (`512`-byte sectors).

> **Safety:** Never run `fastboot erase boot`! Stock LK ignores `fastboot boot`, and erasing `boot` causes a black-screen brick requiring BROM recovery.

## 1. Build the Kernel (`linux-x606v-mt8768ct`)

```sh
make -C linux-x606v-mt8768ct O=out-v0.1.0 ARCH=arm64 LLVM=1 \
  LOCALVERSION= KBUILD_BUILD_USER=lockedmutex KBUILD_BUILD_HOST=x606v-builder \
  rabbit_r1_defconfig lenovo-tb-x606v-server.config

make -C linux-x606v-mt8768ct O=out-v0.1.0 ARCH=arm64 LLVM=1 -j"$(nproc)" \
  LOCALVERSION= KBUILD_BUILD_USER=lockedmutex KBUILD_BUILD_HOST=x606v-builder \
  Image.gz dtbs modules
```

Verify the exact release string:

```sh
make -s -C linux-x606v-mt8768ct O=out-v0.1.0 ARCH=arm64 LLVM=1 LOCALVERSION= kernelrelease
# -> 7.3.5-x606v-lockedmutex-v0.1.0
```

## 2. Build the External Initramfs

```sh
python3 initramfs/build-initramfs.py \
  --sysroot /path/to/busybox-dropbear-sysroot \
  --mode boot \
  --partuuid <TARGET_PARTUUID> \
  --partname userdata \
  --sectors <TARGET_SECTORS> \
  --ssh-pubkey ~/.ssh/lenovo-server.pub \
  --output out/initramfs.cpio.gz
```

The kernel image has `CONFIG_INITRAMFS_SOURCE=""` (no embedded initramfs); the external cpio archive is carried in the Android boot v2 ramdisk slot.

## 3. Build the Alpine Rootfs (With Matching Kernel Modules)

```sh
python3 scripts/build-rootfs.py \
  --alpine-tarball /path/to/alpine-minirootfs-3.25.1-aarch64.tar.gz \
  --kernel-out out-v0.1.0 \
  --kernel-release 7.3.5-x606v-lockedmutex-v0.1.0 \
  --partuuid <TARGET_PARTUUID> \
  --partname userdata \
  --sectors <TARGET_SECTORS> \
  --ssh-pubkey ~/.ssh/lenovo-server.pub \
  --firmware-dir /path/to/stock/vendor-firmware \
  --output out/x606v-alpine-rootfs.tar.gz
```

> **Important:** When upgrading from an older kernel release (e.g. `7.3.5-android17-0-r1-itskenny0+`) to `7.3.5-x606v-lockedmutex-v0.1.0`, you **must** install the matching `/lib/modules/7.3.5-x606v-lockedmutex-v0.1.0/` modules on the tablet (and run `depmod -a`) before Wi-Fi modules can load!

## 4. Package the Android v2 Boot Image

```sh
python3 scripts/package-bootimg.py \
  --base-boot /path/to/reference-boot.img \
  --kernel-gz out-v0.1.0/arch/arm64/boot/Image.gz \
  --kernel-raw out-v0.1.0/arch/arm64/boot/Image \
  --dtb out-v0.1.0/arch/arm64/boot/dts/mediatek/mt6765-lenovo-tb-x606v.dtb \
  --ramdisk out/initramfs.cpio.gz \
  --avb-key /path/to/x606v-avb-rsa2048.pem \
  --stock-dtbo /path/to/stock/dtbo.img \
  --output out/x606v-mt8768ct-v0.1.0-boot.img
```

## 5. Flashing (Only With Verified Backup & Explicit Approval)

```sh
fastboot flash boot out/x606v-mt8768ct-v0.1.0-boot.img
fastboot reboot
```

Always keep `x606v-original-boot.img` and stock `boot.img` ready for immediate rollback.
