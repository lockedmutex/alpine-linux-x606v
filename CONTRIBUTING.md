# Contributing to `alpine-linux-x606v`

## Commit & Signing Requirements

- Always use your **existing effective local Git configuration** (`user.name`, `user.email`, SSH signing key, `commit.gpgsign=true`, `tag.gpgsign=true`).
- Never hardcode author identities, placeholder emails, `localhost` addresses, or GitHub `noreply` addresses.
- Never modify global Git configuration.
- Always commit with `git commit -s` (`Signed-off-by:`).
- Follow **Conventional Commits** for subjects:
  - Example: `feat: introduce Alpine Linux support for Lenovo TB-X606V`
  - Example: `build: improve reproducible boot image generation`
  - Example: `docs: document kernel installation and recovery`
- Always include a detailed commit body covering:
  - Problem statement
  - Implementation details
  - Rationale
  - Affected components
  - Validation performed
- Explicitly distinguish **hardware-tested** validation from **offline-only** validation.
- Never bypass signing (`--no-gpg-sign`) or hooks (`--no-verify`).
- Never invent author identities or sign-offs.
- Never rewrite existing history, amend existing commits, or move existing tags without explicit approval.
- `main` is the primary branch; use feature and fix branches (and Git worktrees when needed) for ongoing development.

## Source-Only Policy

This repository publishes **source only**. Never commit:

- Prebuilt boot images (`*.img`), initramfs archives (`*.cpio.gz`), rootfs tarballs (`*.tar.gz`), kernel modules (`*.ko`), or APKs (`*.apk`)
- Personal SSH public/private keys (`authorized_keys`, `*.key`, `id_*`), server host keys, or AVB private keys (`*.pem`)
- Wi-Fi credentials (`wpa_supplicant.conf`), Cloudflare/Tangled credentials, personal server addresses, usernames, or domains
- Proprietary MediaTek firmware blobs (`*.bin`, `*.cfg`) or stock partition dumps
- Device-unique identifiers (serial numbers, IMEI, MAC addresses, `PARTUUID`s) or personal filesystem paths

All installation-specific inputs must be parameterized and supplied locally at build time.
