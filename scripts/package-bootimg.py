#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 lockedmutex
# SPDX-License-Identifier: BSD-2-Clause

"""
Reusable Android boot header v2 packager for Lenovo TB-X606V (MT8768CT / MT6765).

Wraps the raw FDT in a stock-compatible dt_table (0xd7b7ab1e), preserves the
proven Android v2 header fields and cmdline, checks ARM64 Image/DTB/ramdisk
memory bounds, appends a SHA256_RSA2048 AVB v1.0 hash footer padded to the
exact boot partition size (32 MiB), and validates with avbtool (+ optional
fdtoverlay check against stock dtbo).

NEVER flashes anything!
"""
import argparse
import gzip
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

DEFAULT_CMDLINE = "bootopt=64S3,32N2,64N2 console=ttyS0,921600n1 panic=10 maxcpus=4 clk_ignore_unused"
DEFAULT_PART_SIZE = 33554432


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def align(size: int, page_size: int) -> int:
    return (size + page_size - 1) // page_size * page_size


def main() -> None:
    ap = argparse.ArgumentParser(description="Package X606V Android v2 boot image")
    ap.add_argument("--base-boot", help="Optional reference for legacy header compatibility")
    ap.add_argument("--kernel-gz", required=True, help="Compressed ARM64 Image.gz")
    ap.add_argument("--kernel-raw", required=True, help="Uncompressed ARM64 Image (for bounds check)")
    ap.add_argument("--dtb", required=True, help="Raw compiled FDT (.dtb)")
    ap.add_argument("--ramdisk", required=True, help="External initramfs (.cpio.gz)")
    ap.add_argument("--avb-key", help="RSA-2048 private key PEM for AVB footer")
    ap.add_argument("--output", required=True, help="Output boot image path")
    ap.add_argument("--wrapped-dtb-out", help="Optional path to also write wrapped dt_table image")
    ap.add_argument("--cmdline", default=DEFAULT_CMDLINE, help="Kernel cmdline")
    ap.add_argument("--part-size", type=int, default=DEFAULT_PART_SIZE, help="Boot partition size in bytes")
    ap.add_argument("--stock-dtbo", help="Optional stock dtbo.img for fdtoverlay verification")
    ap.add_argument("--expected-ramdisk-sha256", help="Optional expected SHA-256 of ramdisk")
    ap.add_argument("--avb-salt", help="Optional deterministic hex salt for avbtool")
    args = ap.parse_args()

    k_addr, r_addr, s_addr, tags_addr = 0x40080000, 0x51B00000, 0x40F00000, 0x47880000
    page_sz, hdr_ver, os_ver, hdr_sz, dtb_addr = 2048, 2, 0x14000166, 1660, 0x47880000
    name, id_bytes, extra_cmdline = bytes(16), bytes(32), bytes(1024)
    old_custom = bytes(16)
    s_sz, rec_dtbo_sz, rec_dtbo_off = 0, 0, 0

    if args.base_boot:
        with open(args.base_boot, "rb") as source:
            base = source.read()
        assert base[:8] == b"ANDROID!", "Base image is not an Android boot image"
        k_sz0, k_addr, r_sz0, r_addr, s_sz, s_addr, tags_addr, page_sz, hdr_ver, os_ver = struct.unpack_from("<10I", base, 8)
        assert hdr_ver == 2 and page_sz == 2048, f"Unexpected header v{hdr_ver} page {page_sz}"
        name, id_bytes, extra_cmdline = base[48:64], base[576:608], base[608:1632]
        rec_dtbo_sz, rec_dtbo_off, hdr_sz, _dtb_sz0, dtb_addr = struct.unpack_from("<IQIIQ", base, 1632)
        assert not (s_sz or rec_dtbo_sz or rec_dtbo_off), "Unsupported second stage or recovery DTBO"
        dt_off = page_sz + align(k_sz0, page_sz) + align(r_sz0, page_sz)
        old_dt_hdr = base[dt_off:dt_off + 64]
        magic, _total_sz, dt_hdr_sz, entry_sz, entry_cnt, entries_off, dt_page_sz, dt_ver = struct.unpack_from(">8I", old_dt_hdr)
        assert (magic, dt_hdr_sz, entry_sz, entry_cnt, entries_off, dt_page_sz, dt_ver) == (0xd7b7ab1e, 32, 32, 1, 32, 2048, 0)
        old_custom = old_dt_hdr[48:64]

    compressed_kernel = Path(args.kernel_gz).read_bytes()
    uncompressed_kernel = Path(args.kernel_raw).read_bytes()
    if gzip.decompress(compressed_kernel) != uncompressed_kernel:
        ap.error("Image.gz does not match Image")
    if uncompressed_kernel[56:60] != b"ARM\x64":
        ap.error("Invalid ARM64 Image magic")
    image_size = struct.unpack_from("<Q", uncompressed_kernel, 16)[0]
    assert k_addr + image_size <= dtb_addr, f"Kernel overlaps DTB: {k_addr + image_size:#x} > {dtb_addr:#x}"
    assert dtb_addr + 0x100000 <= r_addr, f"DTB too close to ramdisk: {dtb_addr:#x} vs {r_addr:#x}"

    ramdisk = Path(args.ramdisk).read_bytes()
    ramdisk_digest = sha256(ramdisk)
    if args.expected_ramdisk_sha256 and ramdisk_digest != args.expected_ramdisk_sha256:
        ap.error(f"Ramdisk SHA mismatch: {ramdisk_digest}")

    raw_dtb = Path(args.dtb).read_bytes()
    assert struct.unpack_from(">I", raw_dtb, 0)[0] == 0xd00dfeed, "Invalid FDT magic"
    dt_total = 64 + len(raw_dtb)
    dt_hdr = struct.pack(">8I", 0xd7b7ab1e, dt_total, 32, 32, 1, 32, 2048, 0)
    dt_entry = struct.pack(">4I", len(raw_dtb), 64, 0, 0) + old_custom
    dt_table = dt_hdr + dt_entry + raw_dtb
    if args.wrapped_dtb_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.wrapped_dtb_out)), exist_ok=True)
        Path(args.wrapped_dtb_out).write_bytes(dt_table)

    cmd_bytes = args.cmdline.encode("ascii")
    assert len(cmd_bytes) < 512, "cmdline exceeds Android header field"

    hdr = bytearray(page_sz)
    hdr[:8] = b"ANDROID!"
    struct.pack_into("<10I", hdr, 8, len(compressed_kernel), k_addr, len(ramdisk),
                     r_addr, s_sz, s_addr, tags_addr, page_sz, hdr_ver, os_ver)
    hdr[48:64] = name
    hdr[64:64 + len(cmd_bytes)] = cmd_bytes
    hdr[576:608] = id_bytes
    hdr[608:1632] = extra_cmdline
    struct.pack_into("<IQIIQ", hdr, 1632, rec_dtbo_sz, rec_dtbo_off, hdr_sz, len(dt_table), dtb_addr)

    raw = bytearray(hdr)
    raw += compressed_kernel + b"\x00" * (align(len(compressed_kernel), page_sz) - len(compressed_kernel))
    raw += ramdisk + b"\x00" * (align(len(ramdisk), page_sz) - len(ramdisk))
    raw += dt_table + b"\x00" * (align(len(dt_table), page_sz) - len(dt_table))

    assert align(len(raw), 4096) + 69632 <= args.part_size, "Insufficient partition space for AVB"
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    Path(args.output).write_bytes(raw)

    if not args.avb_key:
        print(f"Unsigned image: {args.output}")
        return

    avb_cmd = [
        "avbtool", "add_hash_footer", "--image", args.output,
        "--partition_size", str(args.part_size), "--partition_name", "boot",
        "--key", args.avb_key, "--algorithm", "SHA256_RSA2048",
        "--rollback_index", "0", "--flags", "0",
    ]
    if args.avb_salt:
        avb_cmd += ["--salt", args.avb_salt]
    subprocess.check_call(avb_cmd)

    final = Path(args.output).read_bytes()
    assert len(final) == args.part_size, f"Expected {args.part_size}, got {len(final)}"
    avb_off = align(len(raw), 4096)
    assert final[avb_off:avb_off + 4] == b"AVB0", "Missing AVB0 magic"
    assert final[-64:-60] == b"AVBf", "Missing AVBf footer"

    rk_off = page_sz
    rr_off = rk_off + align(len(compressed_kernel), page_sz)
    rd_off = rr_off + align(len(ramdisk), page_sz)
    assert sha256(final[rk_off:rk_off + len(compressed_kernel)]) == sha256(compressed_kernel)
    assert sha256(final[rr_off:rr_off + len(ramdisk)]) == ramdisk_digest
    assert struct.unpack_from(">I", final, rd_off)[0] == 0xd7b7ab1e
    assert sha256(final[rd_off + 64:rd_off + 64 + len(raw_dtb)]) == sha256(raw_dtb)

    td = tempfile.mkdtemp(prefix="avb-pkg-")
    try:
        sym = os.path.join(td, "boot.img")
        os.symlink(os.path.abspath(args.output), sym)
        subprocess.check_output(["avbtool", "verify_image", "--image", sym, "--key", args.avb_key], text=True, stderr=subprocess.STDOUT)
        iout = subprocess.check_output(["avbtool", "info_image", "--image", sym], text=True, stderr=subprocess.STDOUT)
    finally:
        shutil.rmtree(td)

    if args.stock_dtbo and os.path.isfile(args.stock_dtbo):
        td2 = tempfile.mkdtemp(prefix="dtbo-pkg-")
        try:
            dtbo0 = Path(args.stock_dtbo).read_bytes()
            e_sz, e_off = struct.unpack_from(">II", dtbo0, 32)
            dtbo0_path = os.path.join(td2, "dtbo0.dtb")
            merged_path = os.path.join(td2, "merged.dtb")
            Path(dtbo0_path).write_bytes(dtbo0[e_off:e_off + e_sz])
            subprocess.check_call(["fdtoverlay", "-i", args.dtb, "-o", merged_path, dtbo0_path])
            dts_out = subprocess.check_output(["dtc", "-I", "dtb", "-O", "dts", merged_path], text=True, stderr=subprocess.DEVNULL)
            assert "sgmicro,sgm37604a" in dts_out, "sgm37604a missing after dtbo overlay!"
            assert "default-brightness-level = <0x00>" in dts_out or "default-brightness-level = <0x0>" in dts_out
            assert dts_out.count("mediatek,quiesce-on-probe") == 3
            assert "lk-dtbo-sink" in dts_out
            print("FDTOVERLAY_CHECK=PASS (sgm37604a=0, quiesce-on-probe=3, lk-dtbo-sink intact)")
        finally:
            shutil.rmtree(td2)

    h = sha256(final)
    Path(args.output + ".sha256").write_text(f"{h}  {os.path.basename(args.output)}\n")
    print(f"OUT_IMG={args.output}")
    print(f"SIZE={len(final)}")
    print(f"SHA256={h}")
    print(f"KERNEL_GZ_SIZE={len(compressed_kernel)} IMAGE_SIZE={image_size} ({image_size/1024/1024:.2f} MiB) END={k_addr + image_size:#x} < DTB={dtb_addr:#x}")
    print(f"KERNEL_GZ_SHA256={sha256(compressed_kernel)}")
    print(f"RAMDISK_SHA256={ramdisk_digest}")
    print(f"DTB_SHA256={sha256(raw_dtb)}")
    print(f"DT_TABLE_SIZE={len(dt_table)}")
    print(f"CMDLINE={args.cmdline}")
    print("AVB_VERIFY=PASS")
    print(iout.strip())


if __name__ == "__main__":
    main()
