#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 lockedmutex
# SPDX-License-Identifier: BSD-2-Clause

"""
Build an Alpine Linux initramfs (.cpio.gz) from a prepared sysroot directory
and alpine-x606v/initramfs/init.in template.
"""
import argparse
import gzip
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def pack_initramfs(sysroot: str, output_path: str) -> None:
    entries = []
    for directory, subdirectories, filenames in os.walk(sysroot):
        subdirectories.sort()
        entries.append(os.path.relpath(directory, sysroot))
        for filename in sorted(filenames):
            entries.append(os.path.relpath(os.path.join(directory, filename), sysroot))
        # os.walk does not descend into directory symlinks, but cpio needs them.
        for subdirectory in subdirectories:
            path = os.path.join(directory, subdirectory)
            if os.path.islink(path):
                entries.append(os.path.relpath(path, sysroot))

    archive = subprocess.run(
        ["cpio", "-o", "-H", "newc", "-R", "0:0", "--quiet"],
        cwd=sysroot,
        input=("\n".join(dict.fromkeys(entries)) + "\n").encode("utf-8"),
        stdout=subprocess.PIPE,
    )
    if archive.returncode:
        raise RuntimeError(f"cpio failed for {sysroot} (status {archive.returncode})")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with gzip.open(output_path, "wb", compresslevel=6) as compressed_archive:
        compressed_archive.write(archive.stdout)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build X606V initramfs.cpio.gz")
    ap.add_argument("--sysroot", required=True, help="Prepared BusyBox + Dropbear base directory")
    ap.add_argument("--template", default=os.path.join(os.path.dirname(__file__), "init.in"))
    ap.add_argument("--mode", choices=("boot", "install"), default="boot")
    ap.add_argument("--partuuid", required=True, help="Target root PARTUUID (lowercase)")
    ap.add_argument("--partname", required=True, help="Target root PARTNAME (e.g. userdata)")
    ap.add_argument("--sectors", required=True, help="Target root size in 512-byte sectors")
    ap.add_argument("--ssh-pubkey", required=True, help="Path to SSH authorized public key")
    ap.add_argument("--output", required=True, help="Output .cpio.gz path")
    args = ap.parse_args()

    td = tempfile.mkdtemp(prefix="x606v-initrd-")
    try:
        shutil.copytree(args.sysroot, td, symlinks=True, dirs_exist_ok=True)
        init_txt = Path(args.template).read_text()
        init_txt = (
            init_txt.replace("@MODE@", args.mode)
            .replace("@TARGET_PARTUUID@", args.partuuid.lower())
            .replace("@TARGET_PARTNAME@", args.partname)
            .replace("@TARGET_SECTORS@", str(args.sectors))
        )
        init_path = os.path.join(td, "init")
        Path(init_path).write_text(init_txt)
        os.chmod(init_path, 0o755)
        os.makedirs(os.path.join(td, "newroot"), exist_ok=True)
        ssh_dir = os.path.join(td, "root/.ssh")
        os.makedirs(ssh_dir, exist_ok=True)
        os.chmod(ssh_dir, 0o700)
        public_key = Path(args.ssh_pubkey).read_text().strip()
        authorized_keys = Path(ssh_dir) / "authorized_keys"
        authorized_keys.write_text(public_key + "\n")
        authorized_keys.chmod(0o600)
        pack_initramfs(td, args.output)
    finally:
        shutil.rmtree(td)

    data = Path(args.output).read_bytes()
    print(f"OUT={args.output} SIZE={len(data)} SHA256={hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
