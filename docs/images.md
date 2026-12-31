# What each image does

The **boot image** starts Linux. It contains the kernel, a device tree
that describes the tablet’s hardware, and a small temporary filesystem
called an initramfs. Your installed Alpine system and files live on the
internal eMMC, in a separate ext4 filesystem.

## Upgrade image

The upgrade initramfs checks the partition name, UUID and size, mounts the
existing Alpine filesystem, and hands control to it. A separate
`modules.tar.gz` contains the drivers that must be installed under
`/lib/modules/<kernel-release>/` before booting the new kernel. Keep the
previous boot image and modules so you can roll back.

If the initramfs cannot mount the expected filesystem, it starts a
RAM-only rescue environment. Dropbear accepts SSH over USB with the
public key you configured. The new build does not open root shells on
the USB serial or hardware UART consoles. The older known-good boot
image did open those shells in rescue mode.

## Standalone rescue image

The planned rescue image will boot straight into a small Alpine system in
RAM. It will be usable when the installed Alpine filesystem is missing.
A future fresh-install workflow will use a separate persistent rootfs
archive. Building an image will not write to the tablet.

## Versioning and validation

Use the distribution release version for these images. The build
metadata records the separate kernel version and source commit.
Older build records use numbered bring-up stages; those names are
historical. A successful build and offline checks do not establish that
the new image boots on hardware.
