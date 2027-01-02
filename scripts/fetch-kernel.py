#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 lockedmutex
# SPDX-License-Identifier: BSD-2-Clause

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen


KERNEL_FILES = {
    "Image.gz",
    "System.map",
    "kernel-build.txt",
    "kernel.config",
    "modules.tar.gz",
    "mt6765-lenovo-tb-x606v.dtb",
}


def find_release_asset(repository, name):
    page = 1
    while True:
        url = f"https://api.github.com/repos/{repository}/releases?per_page=100&page={page}"
        with urlopen(url, timeout=30) as response:
            releases = json.load(response)
        for release in releases:
            if release["draft"]:
                continue
            for asset in release["assets"]:
                if asset["name"] == name:
                    return asset
        if len(releases) < 100:
            return None
        page += 1


def verify_digest(archive, digest):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Kernel release asset has no valid SHA-256 digest")
    with archive.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != digest.removeprefix("sha256:"):
        raise ValueError(f"Kernel release asset checksum mismatch: {archive.name}")


def cache_release_bundle(repository, name, cache):
    asset = find_release_asset(repository, name)
    if asset is None:
        return None
    url = asset["browser_download_url"]
    if not url.startswith(f"https://github.com/{repository}/releases/download/"):
        raise ValueError("Unexpected kernel asset download URL")
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("GitHub did not provide a SHA-256 digest for the kernel asset")
    cache.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache.parent) as directory:
        # Expose the cache entry only after verifying the archive.
        staged = Path(directory) / "verified"
        staged.mkdir()
        archive = staged / name
        with urlopen(url, timeout=60) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        verify_digest(archive, digest)
        (staged / "digest").write_text(digest + "\n")
        staged.rename(cache)
    return cache / name


def unpack_kernel_bundle(archive, destination, expected):
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        if (
            len(members) != len(KERNEL_FILES)
            or {member.name for member in members} != KERNEL_FILES
            or not all(member.isfile() for member in members)
        ):
            raise ValueError("Unexpected files in the prebuilt kernel bundle")
        with bundle.extractfile("kernel-build.txt") as manifest:
            metadata = dict(line.split("=", 1) for line in manifest.read().decode().splitlines())
        for key, value in expected.items():
            if metadata.get(key) != value:
                raise ValueError(f"Prebuilt kernel {key} does not match build.toml")
        destination.mkdir()
        for member in members:
            with bundle.extractfile(member) as source, (destination / member.name).open("wb") as output:
                shutil.copyfileobj(source, output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--llvm", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        parser.error("the kernel commit must be an exact 40-character Git commit")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repository, re.ASCII):
        parser.error("repository must be an owner/name pair")
    name = f"kernel-{args.commit}.tar.gz"
    cache = args.cache / args.commit
    archive = cache / name
    digest = cache / "digest"
    try:
        if cache.exists():
            verify_digest(archive, digest.read_text().strip())
        elif args.offline or cache_release_bundle(args.repository, name, cache) is None:
            print(f"No released kernel bundle available for {args.commit}", file=sys.stderr)
            return 3
        unpack_kernel_bundle(archive, args.output, {
            "kernel_commit": args.commit,
            "kernel_release": args.release,
            "llvm": args.llvm,
        })
    except (OSError, ValueError, KeyError, tarfile.TarError) as error:
        print(f"Prebuilt kernel: {error}", file=sys.stderr)
        return 1
    print(f"Using verified kernel bundle {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
