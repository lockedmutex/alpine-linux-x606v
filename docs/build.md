# Build a kernel upgrade

For local packaging, use Linux with Go Task, Python 3.11 or later, curl,
GNU tar and cpio, gzip, and OpenSSH tools. Compiling from source also
needs Git, kmod, and the [kernel build prerequisites], including the
Clang and LLD version in `build.toml`. The build does not install host
packages for you.
On Fedora, the `go-task` package installs the command as `go-task`.
Use `go-task` in place of `task` in the examples below.

1. Copy `config.local.example.toml` to `config.local.toml`. Enter the
   existing Alpine partition’s UUID, partition name, and size in 512-byte
   sectors from your installation records. Point `ssh_pubkey` to your
   OpenSSH Ed25519 **public** key. The builder puts that key inside the
   rescue environment and strips its comment.
2. Run `X606V_KERNEL_SOURCE=release task upgrade` to package without
   compiling. The task looks for `kernel-<commit>.tar.gz` in published
   releases of this project. It checks GitHub's SHA-256 asset digest,
   the kernel commit, release string, compiler version, and the
   resolved kernel configuration before packing your initramfs.
   The unsigned boot image and matching kernel files go in
   `dist/upgrade/`. Plain `task upgrade` falls back to Kbuild only if
   no matching bundle exists; failed downloads and mismatches stop the
   build. Use `X606V_KERNEL_SOURCE=source` to force Kbuild.
3. Run `task upgrade:verify` to check that bundle. For local signing,
   install `avbtool` and run `AVB_KEY=/path/to/key.pem task upgrade:sign`.
   This creates `dist/upgrade/boot.img` without modifying the unsigned
   image. The unsigned image is a build artifact and should not be flashed.

Use `X606V_CACHE` for Alpine downloads. Verified release bundles are
reused from `out/kernel-releases/`. Set `X606V_OFFLINE=1` to use cached
files only; a source build also needs the pinned commit already in
`out/kernel-source/`. Move an existing `dist/upgrade/` bundle out of
the way before building another one.

The bundle is specific to your device profile. Keep it local. The build
does not connect to the tablet or install anything on it.

The new boot image preserves the known-good payload layout and kernel
command line. It does not copy the old boot header’s image ID or the
old initramfs archive. The generated image still needs a supervised
hardware test before it can be called a known-good replacement.

[kernel build prerequisites]: https://github.com/lockedmutex/linux-x606v-mt8768ct/tree/v0.3.0#building

## Build on GitHub

Pull requests and pushes to `main` verify the build on a GitHub-hosted
`ubuntu-latest` runner. An LLVM setup action installs the official Linux toolchain
at the version pinned in `build.toml`, directly on the runner. The
configuration check ignores the descriptive compiler banner, the pahole
version probe, and Rust compiler probes for this Rust-disabled kernel.
It still checks the LLVM versions and kernel feature settings, including
BTF support. The build requires pahole 1.31 or newer.
Download the verified bundle under **Actions**, or start a build
manually from the **Build Alpine Linux for TB-X606V** workflow.
CI uses sccache for Clang compilation. The post-job cache statistics
show object cache hits; linking and packaging still run. Local builds
use Clang directly unless `X606V_USE_SCCACHE=1` is set and `sccache`
is installed.

Pushing a plain version tag such as `v0.4.1` publishes a regular GitHub
source release after CI passes. To release a new kernel, push
the kernel source, then update the pinned commit, release string,
toolchain version if needed, and reference configuration checksum in
`build.toml` before pushing an Alpine release tag. CI always builds
from that source. Follow the release's Actions link and download the
`x606v-build-*` artifact. It includes the individual files under
`preview/` and a complete `x606v-build.tar.gz` with its checksum.

The unsigned preview image has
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
