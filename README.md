# Alpine Linux for the Lenovo TB-X606V

Alpine Linux for headless use on the Lenovo Tab M10 FHD Plus (TB-X606V).
This repository builds and verifies the boot images, initramfs and headless
services for the tablet. The [kernel source](https://github.com/lockedmutex/linux-x606v-mt8768ct)
lives in a separate repository.

## Status

Linux `7.3.11-lockedmutex-v0.4.0` passed short tests for USB SSH, Wi-Fi,
eMMC, microSD detection and DRAM scaling on the TB-X606V. Long-duration
stability testing is still pending. The port still uses
`maxcpus=4 clk_ignore_unused` at boot; Alpine brings the remaining CPU
cores online afterward. The display and touchscreen are outside the
headless scope.

## What is in this repository

- `scripts/build.sh` and `Taskfile.yml` build, sign and verify boot images.
- `initramfs/` and `openrc/` hold the rescue initramfs and system services.
- `build.toml` pins the kernel commit, toolchain and release string.
- `docs/` covers building, images, installation, limitations and recovery.

## Requirements

- An unlocked bootloader and an existing Alpine installation on the tablet.
- A local `config.local.toml` with your partition details and SSH public key.
- A locally signed boot image before flashing.

## Quick start

```sh
cp config.local.example.toml config.local.toml
task upgrade
AVB_KEY=/path/to/key.pem task upgrade:sign
```

Fill in `config.local.toml` before running the tasks. On Fedora, use
`go-task`. Releases link to CI builds of the kernel, device tree and
matching modules; CI images are unsigned.

## Documentation

- [Build and sign a boot image](docs/build.md)
- [What each image does](docs/images.md)
- [Installation guide (v0.1.0, historical)](docs/installation.md)
- [Limitations and kernel notes](docs/limitations.md)
- [Recovery guide (v0.1.0, historical)](docs/recovery.md)

Issues and patches are welcome. Include the tablet model, kernel
version, what you tested, and logs with private details removed.

This repository is licensed under [BSD-2-Clause](LICENSE). The kernel
and Alpine packages keep their own licenses.
