#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Parameterized Alpine Linux ARM64 rootfs builder for Lenovo TB-X606V (MT8768CT).

Does NOT embed private keys, Wi-Fi credentials, MAC addresses, or hardcoded
device PARTUUIDs. Pass your own values via CLI flags.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile

WIFI_MODULES = [
    ("crc8", "lib/crc/crc8.ko"),
    ("btif", "drivers/staging/mtk-connectivity/btif/mtk_btif_drv.ko"),
    ("wmt", "drivers/staging/mtk-connectivity/wmt/wmt_drv.ko"),
    ("wlan_adaptor", "drivers/staging/mtk-connectivity/wlan_adaptor/wmt_chrdev_wifi.ko"),
    ("gen4m", "drivers/staging/mtk-connectivity/gen4m/wlan_drv_gen4m.ko"),
]

FW_FILES = [
    "WIFI_RAM_CODE_soc1_0_1_1.bin",
    "soc1_0_patch_mcu_1_1_hdr.bin",
    "soc1_0_ram_mcu_1_1_hdr.bin",
    "soc1_0_ram_wifi_1_1_hdr.bin",
    "soc1_0_ram_bt_1_1_hdr.bin",
    "WMT_SOC.cfg",
    "wifi.cfg",
    "txpowerctrl.cfg",
]


def wf(root: str, rel: str, content: str, mode: int = 0o644) -> None:
    p = os.path.join(root, rel.lstrip("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(content)
    os.chmod(p, mode)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Alpine Linux rootfs tarball for X606V")
    ap.add_argument("--alpine-tarball", required=True, help="Official alpine-minirootfs-*-aarch64.tar.gz")
    ap.add_argument("--kernel-out", required=True, help="Kernel out-of-tree build directory (with .ko modules)")
    ap.add_argument("--kernel-release", required=True, help="Exact kernel release (e.g. 7.3.5-x606v-lockedmutex-v0.1.0)")
    ap.add_argument("--partuuid", required=True, help="Target root PARTUUID")
    ap.add_argument("--partname", required=True, help="Target root PARTNAME (e.g. userdata)")
    ap.add_argument("--sectors", required=True, help="Target root size in 512-byte sectors")
    ap.add_argument("--ssh-pubkey", required=True, help="SSH public key for /root/.ssh/authorized_keys")
    ap.add_argument("--firmware-dir", help="Optional local stock vendor-firmware directory (never redistributed)")
    ap.add_argument("--apk-dir", help="Optional offline APK directory to copy into /root/stage2-apks")
    ap.add_argument("--hostname", default="x606v-server")
    ap.add_argument("--output", required=True, help="Output rootfs .tar.gz path")
    args = ap.parse_args()

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    openrc_dir = os.path.join(repo_root, "openrc")
    td = tempfile.mkdtemp(prefix="x606v-rootfs-")
    try:
        with tarfile.open(args.alpine_tarball, "r:gz") as tf:
            tf.extractall(td, filter="fully_trusted")

        # Install stripped loadable kernel modules matching kernel_release
        for sub, rel_ko in WIFI_MODULES:
            src_ko = os.path.join(args.kernel_out, rel_ko)
            if not os.path.isfile(src_ko):
                raise FileNotFoundError(f"Missing kernel module: {src_ko}")
            dst_dir = (
                os.path.join(td, f"lib/modules/{args.kernel_release}/kernel/lib/crc")
                if sub == "crc8"
                else os.path.join(td, f"lib/modules/{args.kernel_release}/kernel/drivers/staging/mtk-connectivity/{sub}")
            )
            os.makedirs(dst_dir, exist_ok=True)
            dst_ko = os.path.join(dst_dir, os.path.basename(src_ko))
            shutil.copy2(src_ko, dst_ko)
            subprocess.check_call(["llvm-strip", "--strip-debug", dst_ko])

        if args.firmware_dir:
            fw_dst = os.path.join(td, "lib/firmware")
            os.makedirs(fw_dst, exist_ok=True)
            for fn in FW_FILES:
                sp = os.path.join(args.firmware_dir, fn)
                if not os.path.isfile(sp):
                    raise FileNotFoundError(f"Missing firmware file: {sp}")
                shutil.copy2(sp, os.path.join(fw_dst, fn))
                os.chmod(os.path.join(fw_dst, fn), 0o644)

        if args.apk_dir:
            apk_dst = os.path.join(td, "root/stage2-apks")
            os.makedirs(apk_dst, exist_ok=True)
            for fn in sorted(os.listdir(args.apk_dir)):
                if fn.endswith(".apk"):
                    shutil.copy2(os.path.join(args.apk_dir, fn), os.path.join(apk_dst, fn))

        pub = open(args.ssh_pubkey).read().strip()
        wf(td, "/root/.ssh/authorized_keys", pub + "\n", 0o600)
        os.chmod(os.path.join(td, "root/.ssh"), 0o700)

        wf(td, "/etc/hostname", f"{args.hostname}\n")
        wf(td, "/etc/hosts", f"127.0.0.1\tlocalhost {args.hostname}\n::1\t\tlocalhost {args.hostname}\n")
        wf(td, "/etc/fstab", f"PARTUUID={args.partuuid.lower()}\t/\text4\trw,noatime,errors=remount-ro\t0 1\n")
        wf(td, "/etc/apk/repositories",
           "https://dl-cdn.alpinelinux.org/alpine/v3.25/main\n"
           "https://dl-cdn.alpinelinux.org/alpine/v3.25/community\n")
        wf(td, "/etc/resolv.conf", "nameserver 1.1.1.1\nnameserver 8.8.8.8\n")

        # Install OpenRC scripts & helpers
        guard = open(os.path.join(openrc_dir, "x606v-storage-guard.in")).read()
        guard = (
            guard.replace("@TARGET_PARTUUID@", args.partuuid.lower())
            .replace("@TARGET_PARTNAME@", args.partname)
            .replace("@TARGET_SECTORS@", str(args.sectors))
        )
        wf(td, "/usr/local/sbin/x606v-storage-guard", guard, 0o755)
        for src, dst, mode in [
            ("x606v-usb-gadget-up", "/usr/local/sbin/x606v-usb-gadget-up", 0o755),
            ("achilles6-wifi-start", "/usr/local/sbin/achilles6-wifi-start", 0o755),
            ("x606v-storage-guard.initd", "/etc/init.d/x606v-storage-guard", 0o755),
            ("x606v-usb-net.initd", "/etc/init.d/x606v-usb-net", 0o755),
            ("achilles6-wifi.initd", "/etc/init.d/achilles6-wifi", 0o755),
            ("achilles6-cpus.initd", "/etc/init.d/achilles6-cpus", 0o755),
            ("x606v-wifi-net.initd", "/etc/init.d/x606v-wifi-net", 0o755),
            ("sshd.initd", "/etc/init.d/sshd", 0o755),
            ("chronyd.initd", "/etc/init.d/chronyd", 0o755),
            ("watchdog.initd", "/etc/init.d/watchdog", 0o755),
            ("x606v-wifi-manual.conf", "/etc/modprobe.d/x606v-wifi-manual.conf", 0o644),
        ]:
            shutil.copy2(os.path.join(openrc_dir, src), os.path.join(td, dst.lstrip("/")))
            os.chmod(os.path.join(td, dst.lstrip("/")), mode)

        wf(td, "/etc/inittab",
           "::sysinit:/sbin/openrc sysinit\n"
           "::sysinit:/sbin/openrc boot\n"
           "::sysinit:/usr/local/sbin/x606v-usb-gadget-up\n"
           "::wait:/sbin/openrc default\n"
           "ttyGS0::respawn:/sbin/getty -L 115200 ttyGS0 vt100\n"
           "::ctrlaltdel:/sbin/reboot\n"
           "::shutdown:/sbin/openrc shutdown\n")

        def _root_owner(ti: tarfile.TarInfo) -> tarfile.TarInfo:
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            return ti

        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with tarfile.open(args.output, "w:gz") as tf:
            tf.add(td, arcname=".", filter=_root_owner)
    finally:
        shutil.rmtree(td)

    data = open(args.output, "rb").read()
    print(f"OUT={args.output} SIZE={len(data)} SHA256={hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
