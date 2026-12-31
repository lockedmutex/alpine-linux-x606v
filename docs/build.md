# Build a kernel upgrade

Use a Linux build host with Go Task, Python 3.11 or later, Git, curl, GNU
tar and cpio, gzip, OpenSSH tools, kmod, and the [kernel build prerequisites].
The pinned kernel profile uses Clang and LLD 23.1.8. Install the host
tools before starting; the build does not install packages for you.
On Fedora, the `go-task` package installs the command as `go-task`.
Use `go-task` in place of `task` in the examples below.

1. Copy `config.local.example.toml` to `config.local.toml`. Enter the
   existing Alpine partition’s UUID, partition name, and size in 512-byte
   sectors from your installation records. Point `ssh_pubkey` to your
   OpenSSH Ed25519 **public** key. The builder puts that key inside the
   rescue environment and strips its comment.
2. Run `task upgrade`. It fetches the pinned kernel source, verifies the
   Alpine downloads and resulting kernel configuration, and invokes
   Kbuild. It writes an unsigned boot image, matching modules, the
   kernel configuration, device tree, and checksums to `dist/upgrade/`.
3. Run `task upgrade:verify` to check that bundle. For local signing,
   install `avbtool` and run `AVB_KEY=/path/to/key.pem task upgrade:sign`.
   This creates `dist/upgrade/boot.img` without modifying the unsigned
   image. The unsigned image is a build artifact and should not be flashed.

Use `X606V_CACHE` to reuse an existing download directory and
`X606V_OFFLINE=1` to prohibit downloads and kernel fetches. An offline
build also needs the pinned commit in `out/kernel-source/` from an
earlier build. Move an existing `dist/upgrade/` bundle out of the way
before building another one.

The bundle is specific to your device profile. Keep it local. The build
does not connect to the tablet or install anything on it.

The new boot image preserves the known-good payload layout and kernel
command line. It does not copy the old boot header’s image ID or the
old initramfs archive. The generated image still needs a supervised
hardware test before it can be called a known-good replacement.

[kernel build prerequisites]: https://github.com/lockedmutex/linux-x606v-mt8768ct/tree/v0.2.0#building

## Build on GitHub

Pull requests and pushes to `main` build a preview on a GitHub-hosted
`ubuntu-latest` runner. An LLVM setup action installs the official Linux toolchain
at the version pinned in `build.toml`, directly on the runner. The
configuration check ignores the descriptive compiler banner, the pahole
version probe, and Rust compiler probes for this Rust-disabled kernel.
It still checks the LLVM versions and kernel feature settings, including
BTF support. The build requires pahole 1.31 or newer.
Download the verified bundle under **Actions**, or start a build
manually from the **Build preview** workflow.

Pushing a prerelease tag such as `v0.1.0-rc.1` publishes that tag’s
verified bundle as a GitHub prerelease. The unsigned preview image has
no device profile or SSH key. Its initramfs stops before looking for
disks or starting rescue services. Use the local upgrade build for a
device-specific image.

| Setting | Where it belongs |
| --- | --- |
| Installed root partition UUID, name and sector count | `config.local.toml` |
| USB rescue SSH public key | A local OpenSSH public key file referenced by `config.local.toml` |
| AVB private signing key | Local key file passed through `AVB_KEY` only when signing |
| Boot header, load addresses, DTB and boot partition capacity | Shared board settings in the source; these apply to the TB-X606V model |
| Wi-Fi credentials, MAC addresses, SSH host keys, proprietary firmware and server settings | Outside the CI and upgrade image builds |
