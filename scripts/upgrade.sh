#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
set -eu
umask 077
export LC_ALL=C
cd "$(dirname "$0")/.."
project=$PWD
artifacts=$project/dist/upgrade
image_name=boot-upgrade-unsigned.img
mode=boot
cache=${X606V_CACHE:-$project/out/downloads}
work=
locked=no

fail() {
	printf '%s\n' "$*" >&2
	exit 1
}

cleanup() {
	if [ -n "$work" ]; then
		rm -rf -- "$work"
	fi
	if [ "$locked" = yes ]; then
		rmdir "$project/.build.lock"
	fi
}

config() {
	python3 - "$@" <<'PY'
import sys
import tomllib

with open(sys.argv[1], "rb") as stream:
    value = tomllib.load(stream)
for key in sys.argv[2:]:
    value = value[key]
if isinstance(value, dict):
    for name, (directory, digest) in value.items():
        print(name, directory, digest)
else:
    print(value)
PY
}

require() {
	for tool do
		command -v "$tool" >/dev/null 2>&1 || fail "Missing host tool: $tool"
	done
}

start_work() {
	mkdir -p "$project/out" "$project/dist"
	mkdir "$project/.build.lock" || fail "Another upgrade command is running (or left .build.lock after interruption)"
	locked=yes
	trap cleanup EXIT
	trap 'exit 1' HUP INT TERM
	work=$(mktemp -d "$project/dist/.upgrade.XXXXXXXX")
}

download_inputs() {
	mkdir -p "$cache"
	mirror=$(config build.toml alpine mirror)
	config build.toml alpine files > "$work/downloads"
	while read -r name directory digest; do
		if [ ! -f "$cache/$name" ]; then
			[ "${X606V_OFFLINE:-0}" = 0 ] || fail "Offline cache miss: $name"
			curl --fail --location --silent --show-error \
				"$mirror/$directory/$name" -o "$work/download"
			printf '%s  %s\n' "$digest" "$work/download" | sha256sum -c -
			mv "$work/download" "$cache/$name"
		fi
		printf '%s  %s\n' "$digest" "$cache/$name" | sha256sum -c -
	done < "$work/downloads"
}

kbuild() {
	make -C "$source" O="$kernel_out" ARCH=arm64 LLVM=1 LOCALVERSION= \
		KBUILD_BUILD_USER=lockedmutex KBUILD_BUILD_HOST=x606v-builder \
		KCFLAGS=-mtune=cortex-a53 "$@"
}

verify_kernel_config() {
	resolved_config=$kernel_out/.config
	if grep -q '^CONFIG_RUST=[ym]$' "$resolved_config"; then
		fail "The pinned kernel profile must not enable Rust"
	fi
	pahole_version=$(sed -n 's/^CONFIG_PAHOLE_VERSION=//p' "$resolved_config")
	[ "${pahole_version:-0}" -ge 131 ] || fail "pahole 1.31 or newer is required"

	normalized_config=$work/kernel.config.normalized
	sed -E '/^CONFIG_(CC_VERSION_TEXT|PAHOLE_VERSION|RUSTC_VERSION|RUSTC_LLVM_VERSION|RUSTC_LLVM_MAJOR_VERSION|RUSTC_CLANG_LLVM_COMPATIBLE|RUSTC_HAS_[A-Z0-9_]+)=/d' \
		"$resolved_config" > "$normalized_config"
	expected_digest=$(config build.toml kernel config_sha256_without_host_probes)
	if ! printf '%s  %s\n' "$expected_digest" "$normalized_config" | sha256sum -c -; then
		sha256sum "$normalized_config" >&2
		fail "Resolved kernel configuration differs from the pinned profile"
	fi
}

build_kernel() {
	revision=$(config build.toml kernel commit)
	source=$project/out/kernel-source
	kernel_out=$project/out/kernel-build
	if [ ! -d "$source/.git" ]; then
		git init -q "$source"
	fi
	if ! git -C "$source" cat-file -e "$revision^{commit}" 2>/dev/null; then
		[ "${X606V_OFFLINE:-0}" = 0 ] || fail "Offline kernel cache miss: $revision"
		url=$(config build.toml kernel url)
		git -C "$source" fetch --no-tags --depth=1 "$url" "$revision"
	fi
	git -C "$source" -c advice.detachedHead=false checkout --detach "$revision"
	[ "$(git -C "$source" rev-parse HEAD)" = "$revision" ] || fail "Wrong kernel revision"
	[ -z "$(git -C "$source" status --porcelain --untracked-files=all)" ] || fail "Kernel source cache has local changes"
	mkdir -p "$kernel_out"
	kbuild rabbit_r1_defconfig lenovo-tb-x606v-server.config
	kbuild syncconfig
	verify_kernel_config
	actual_release=$(kbuild -s --no-print-directory kernelrelease)
	[ "$actual_release" = "$release" ] || fail "Unexpected kernel release: $actual_release"
	kbuild -j "${JOBS:-$(nproc)}" Image.gz dtbs modules
	kbuild INSTALL_MOD_PATH="$work/modules" INSTALL_MOD_STRIP=1 modules_install
	rm -f "$work/modules/lib/modules/$release/build" "$work/modules/lib/modules/$release/source"
	depmod -b "$work/modules" "$release"
}

read_profile() {
	profile=${X606V_PROFILE:-config.local.toml}
	partuuid=$(config "$profile" root partuuid | tr '[:upper:]' '[:lower:]')
	partname=$(config "$profile" root partname)
	sectors=$(config "$profile" root sectors)
	public_key=$(config "$profile" rescue ssh_pubkey)
	printf '%s\n' "$partuuid" | grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$' ||
		fail "Invalid root PARTUUID in $profile"
	case $partname in ''|*[!a-zA-Z0-9_.-]*) fail "Invalid root partition name in $profile";; esac
	printf '%s\n' "$sectors" | grep -Eq '^[1-9][0-9]*$' || fail "Invalid root partition size in $profile"
	[ -f "$public_key" ] || fail "Missing rescue SSH public key"
	head -n 1 "$public_key" | grep -Eq '^ssh-ed25519 [A-Za-z0-9+/]+=*( |$)' ||
		fail "Use an Ed25519 OpenSSH public key for USB rescue"
	ssh-keygen -lf "$public_key" >/dev/null
}

build_ramdisk() {
	root=$work/sysroot
	mkdir -p "$root"
	while read -r name directory digest; do
		case $name in
			*.tar.gz) tar -xzf "$cache/$name" --same-permissions --no-same-owner -C "$root";;
			*.apk)
				tar --ignore-zeros --warning=no-unknown-keyword -xzf "$cache/$name" \
					--same-permissions --no-same-owner --exclude='.SIGN.*' --exclude='.PKGINFO' -C "$root"
				;;
		esac
	done < "$work/downloads"
	sed -e "s/@MODE@/$mode/g" -e "s/@TARGET_PARTUUID@/$partuuid/g" \
		-e "s/@TARGET_PARTNAME@/$partname/g" -e "s/@TARGET_SECTORS@/$sectors/g" \
		initramfs/init.in > "$root/init"
	chmod 755 "$root/init"
	mkdir -p "$root/newroot"
	if [ "$mode" = boot ]; then
		mkdir -p "$root/root/.ssh"
		chmod 700 "$root/root/.ssh"
		awk 'NR == 1 {print $1, $2; exit}' "$public_key" > "$root/root/.ssh/authorized_keys"
		chmod 600 "$root/root/.ssh/authorized_keys"
	fi
	[ -x "$root/bin/busybox" ] && [ -x "$root/usr/sbin/dropbear" ] || fail "Incomplete initramfs sysroot"
	(
		cd "$root"
		find . -exec touch -h -d "@${SOURCE_DATE_EPOCH:-0}" {} +
		find . -print0 > "$work/cpio.entries"
		sort -z "$work/cpio.entries" > "$work/cpio.sorted"
		cpio --null --reproducible --quiet -o -H newc -R 0:0 < "$work/cpio.sorted" > "$work/ramdisk.cpio"
	)
	gzip -n -c "$work/ramdisk.cpio" > "$work/initramfs.cpio.gz"
}

stage_upgrade() {
	destination=$work/artifacts
	boot=$kernel_out/arch/arm64/boot
	mkdir "$destination"
	cp "$kernel_out/.config" "$destination/kernel.config"
	cp "$boot/dts/mediatek/mt6765-lenovo-tb-x606v.dtb" "$destination/"
	python3 scripts/package-bootimg.py --kernel-raw "$boot/Image" --kernel-gz "$boot/Image.gz" \
		--dtb "$destination/mt6765-lenovo-tb-x606v.dtb" --ramdisk "$work/initramfs.cpio.gz" \
		--output "$destination/$image_name"
	tar --sort=name --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 \
		-C "$work/modules" -cf "$work/modules.tar" lib/modules
	gzip -n -c "$work/modules.tar" > "$destination/modules.tar.gz"
	find "$work/modules" -name '*.ko' -exec sh -ec '
		release=$1; shift
		for module do
			vermagic=$(modinfo -F vermagic "$module")
			[ "${vermagic%% *}" = "$release" ] || { printf "Wrong vermagic: %s\n" "$module" >&2; exit 1; }
		done
	' sh "$release" {} +
	[ -s "$work/modules/lib/modules/$release/modules.dep" ] || fail "Module dependency index is missing"
	cp "$work/downloads" "$destination/alpine-inputs.txt"
	printf 'kernel_commit=%s\nkernel_release=%s\nllvm=%s\nimage_mode=%s\nvalidation=offline-only\n' \
		"$revision" "$release" "$llvm" "$mode" > "$destination/build-metadata.txt"
	(
		cd "$destination"
		sha256sum "$image_name" modules.tar.gz kernel.config \
			mt6765-lenovo-tb-x606v.dtb build-metadata.txt alpine-inputs.txt > SHA256SUMS
		sha256sum -c SHA256SUMS
	)
	mv -T "$destination" "$artifacts"
}

verify() {
	cd "$artifacts"
	sha256sum -c SHA256SUMS
	gzip -t modules.tar.gz
	if [ -f boot.img ]; then
		[ "$(wc -c < boot.img)" -eq 33554432 ] || fail "Signed boot.img is not 32 MiB"
		cmp -n "$(wc -c < boot-upgrade-unsigned.img)" boot-upgrade-unsigned.img boot.img
		avbtool verify_image --image boot.img
	fi
}

sign() {
	require avbtool
	: "${AVB_KEY:?Set AVB_KEY to the path to your local RSA-2048 AVB key}"
	start_work
	[ ! -e "$artifacts/boot.img" ] || fail "Signed boot.img already exists"
	(verify)
	cp "$artifacts/boot-upgrade-unsigned.img" "$work/boot.img"
	avbtool add_hash_footer --image "$work/boot.img" --partition_name boot \
		--partition_size 33554432 --algorithm SHA256_RSA2048 --key "$AVB_KEY"
	avbtool verify_image --image "$work/boot.img" --key "$AVB_KEY"
	mv "$work/boot.img" "$artifacts/boot.img"
}

case ${1:-} in
	preview|verify-preview)
		artifacts=$project/dist/preview
		image_name=boot-ci-preview-unsigned.img
		mode=preview
		partuuid=
		partname=
		sectors=
		;;
esac

case ${1:-} in
	build|preview)
		require python3 git make clang ld.lld nproc tar gzip cpio curl sha256sum depmod modinfo
		llvm=$(config build.toml kernel llvm)
		release=$(config build.toml kernel release)
		[ "$(clang --version | awk 'NR == 1 {print $3}')" = "$llvm" ] || fail "Clang $llvm is required"
		[ "$(ld.lld --version | awk 'NR == 1 {print $2}')" = "$llvm" ] || fail "LLD $llvm is required"
		if [ "$mode" = boot ]; then
			require ssh-keygen
			read_profile
		fi
		start_work
		[ ! -e "$artifacts" ] || fail "Move the existing $artifacts bundle before rebuilding"
		download_inputs
		build_kernel
		build_ramdisk
		stage_upgrade
		;;
	sign) sign;;
	verify|verify-preview) verify;;
	*) fail "Usage: sh scripts/upgrade.sh build|sign|verify|preview|verify-preview";;
esac
