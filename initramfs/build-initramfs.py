#!/usr/bin/env python3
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


def pack_cpio_gz(root_dir: str, out_gz: str) -> None:
    file_list = []
    for dp, dns, fns in os.walk(root_dir):
        dns.sort()
        fns.sort()
        for n in [dp] + [os.path.join(dp, x) for x in fns] + [
            os.path.join(dp, x) for x in dns if os.path.islink(os.path.join(dp, x))
        ]:
            file_list.append(os.path.relpath(n, root_dir))
    seen = set()
    uniq = [x for x in file_list if not (x in seen or seen.add(x))]
    p = subprocess.Popen(
        ["cpio", "-o", "-H", "newc", "-R", "0:0", "--quiet"],
        cwd=root_dir,
        stdout=subprocess.PIPE,
        stdin=subprocess.PIPE,
    )
    cpio_bytes, _ = p.communicate(("\n".join(uniq) + "\n").encode("utf-8"))
    if p.returncode != 0:
        raise RuntimeError("cpio failed")
    os.makedirs(os.path.dirname(os.path.abspath(out_gz)), exist_ok=True)
    with gzip.open(out_gz, "wb", compresslevel=6) as f:
        f.write(cpio_bytes)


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
        init_txt = open(args.template).read()
        init_txt = (
            init_txt.replace("@MODE@", args.mode)
            .replace("@TARGET_PARTUUID@", args.partuuid.lower())
            .replace("@TARGET_PARTNAME@", args.partname)
            .replace("@TARGET_SECTORS@", str(args.sectors))
        )
        init_path = os.path.join(td, "init")
        open(init_path, "w").write(init_txt)
        os.chmod(init_path, 0o755)
        os.makedirs(os.path.join(td, "newroot"), exist_ok=True)
        ssh_dir = os.path.join(td, "root/.ssh")
        os.makedirs(ssh_dir, exist_ok=True)
        os.chmod(ssh_dir, 0o700)
        pub = open(args.ssh_pubkey).read().strip()
        ak = os.path.join(ssh_dir, "authorized_keys")
        open(ak, "w").write(pub + "\n")
        os.chmod(ak, 0o600)
        pack_cpio_gz(td, args.output)
    finally:
        shutil.rmtree(td)

    data = open(args.output, "rb").read()
    print(f"OUT={args.output} SIZE={len(data)} SHA256={hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
