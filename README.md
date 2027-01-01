# Alpine Linux for the Lenovo TB-X606V

Alpine Linux for headless use on the Lenovo Tab M10 FHD Plus (TB-X606V).
This project builds and verifies the kernel, device tree and matching
modules for the tablet. The [kernel source](https://github.com/lockedmutex/linux-x606v-mt8768ct)
lives in a separate repository.

- [Get a release and sign a boot image](docs/build.md)
- [Understand the boot images and recovery](docs/images.md)

The current kernel has booted on the TB-X606V and passed short USB SSH,
Wi-Fi, storage and DRAM scaling checks. Releases link to the verified CI
build files. Sign the boot image locally for your installation.

This repository is licensed under [BSD-2-Clause](LICENSE). The kernel
and Alpine packages keep their own licenses.
