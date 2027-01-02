#!/bin/sh
# SPDX-FileCopyrightText: 2026-2027 lockedmutex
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

prepare_build_workspace() {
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
				"$mirror/$directory/$name" -o "$work/download" || {
				download_status=$?
				printf 'Unable to download Alpine input: %s\n' "$name" >&2
				exit "$download_status"
			}
			printf '%s  %s\n' "$digest" "$work/download" | sha256sum -c -
			mv "$work/download" "$cache/$name"
		fi
		printf '%s  %s\n' "$digest" "$cache/$name" | sha256sum -c -
	done < "$work/downloads"
}

kbuild() {
	if [ "${X606V_USE_SCCACHE:-0}" = 1 ]; then
		set -- 'CC=sccache clang' "$@"
	fi
	make -C "$source" O="$kernel_out" ARCH=arm64 LLVM=1 LOCALVERSION= \
		KBUILD_BUILD_USER=lockedmutex KBUILD_BUILD_HOST=x606v-builder \
		KCFLAGS=-mtune=cortex-a53 "$@"
}

verify_kernel_config() {
	resolved_config=$1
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
	require git make clang ld.lld nproc depmod modinfo
	[ "$(clang --version | awk 'NR == 1 {print $3}')" = "$llvm" ] || fail "Clang $llvm is required"
	[ "$(ld.lld --version | awk 'NR == 1 {print $2}')" = "$llvm" ] || fail "LLD $llvm is required"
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
	verify_kernel_config "$kernel_out/.config"
	actual_release=$(kbuild -s --no-print-directory kernelrelease)
	[ "$actual_release" = "$release" ] || fail "Unexpected kernel release: $actual_release"
	kbuild -j "${JOBS:-$(nproc)}" Image.gz dtbs modules
	kbuild INSTALL_MOD_PATH="$work/modules" INSTALL_MOD_STRIP=1 modules_install
	rm -f "$work/modules/lib/modules/$release/build" "$work/modules/lib/modules/$release/source"
	depmod -b "$work/modules" "$release"
	stage_kernel
}

stage_kernel() {
	# Check the module release before packaging so users cannot install a mixed bundle.
	boot=$kernel_out/arch/arm64/boot
	mkdir "$kernel_files"
	cp "$kernel_out/.config" "$kernel_files/kernel.config"
	cp "$kernel_out/System.map" "$boot/Image.gz" \
		"$boot/dts/mediatek/mt6765-lenovo-tb-x606v.dtb" "$kernel_files/"
	find "$work/modules" -name '*.ko' -exec sh -ec '
		release=$1; shift
		for module do
			vermagic=$(modinfo -F vermagic "$module")
			[ "${vermagic%% *}" = "$release" ] || { printf "Wrong vermagic: %s\n" "$module" >&2; exit 1; }
		done
	' sh "$release" {} +
	[ -s "$work/modules/lib/modules/$release/modules.dep" ] || fail "Module dependency index is missing"
	tar --sort=name --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 \
		-C "$work/modules" -cf "$work/modules.tar" lib/modules
	gzip -n -c "$work/modules.tar" > "$kernel_files/modules.tar.gz"
	printf 'kernel_commit=%s\nkernel_release=%s\nllvm=%s\n' \
		"$revision" "$release" "$llvm" > "$kernel_files/kernel-build.txt"
}

select_kernel() {
	kernel_files=$work/kernel
	kernel_origin=source
	requested_source=${X606V_KERNEL_SOURCE:-auto}
	case $requested_source in
		auto|release|source) ;;
		*) fail "X606V_KERNEL_SOURCE must be auto, release, or source" ;;
	esac
	if [ "$mode" = boot ] && [ "$requested_source" != source ]; then
		set --
		if [ "${X606V_OFFLINE:-0}" != 0 ]; then
			set -- --offline
		fi
		if python3 scripts/fetch-kernel.py \
			--repository "$(config build.toml kernel release_repository)" \
			--commit "$revision" --release "$release" --llvm "$llvm" \
			--cache "$project/out/kernel-releases" --output "$kernel_files" "$@"; then
			verify_kernel_config "$kernel_files/kernel.config"
			kernel_origin=release
			return
		else
			status=$?
		fi
		[ "$status" -eq 3 ] || fail "Unable to use the released kernel bundle"
		[ "$requested_source" = auto ] || fail "A released kernel bundle was required"
		printf 'No matching kernel release; building the pinned source instead\n'
	fi
	build_kernel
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
		# Stable timestamps and entry order keep the archive reproducible.
		find . -exec touch -h -d "@${SOURCE_DATE_EPOCH:-0}" {} +
		find . -print0 > "$work/cpio.entries"
		sort -z "$work/cpio.entries" > "$work/cpio.sorted"
		cpio --null --reproducible --quiet -o -H newc -R 0:0 < "$work/cpio.sorted" > "$work/ramdisk.cpio"
	)
	gzip -n -c "$work/ramdisk.cpio" > "$work/initramfs.cpio.gz"
}

stage_build_artifacts() {
	destination=$work/artifacts
	mkdir "$destination"
	cp "$kernel_files/"* "$destination/"
	gzip -dc "$kernel_files/Image.gz" > "$work/Image"
	python3 scripts/package-bootimg.py --kernel-raw "$work/Image" --kernel-gz "$kernel_files/Image.gz" \
		--dtb "$destination/mt6765-lenovo-tb-x606v.dtb" --ramdisk "$work/initramfs.cpio.gz" \
		--output "$destination/$image_name"
	cp "$work/downloads" "$destination/alpine-inputs.txt"
	cp "$kernel_files/kernel-build.txt" "$destination/build-metadata.txt"
	printf 'kernel_origin=%s\nimage_mode=%s\nvalidation=offline-only\n' \
		"$kernel_origin" "$mode" >> "$destination/build-metadata.txt"
	if [ "$mode" = preview ]; then
		tar --sort=name --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 \
			-C "$kernel_files" -cf "$work/kernel.tar" Image.gz System.map kernel-build.txt \
			kernel.config modules.tar.gz mt6765-lenovo-tb-x606v.dtb
		gzip -n -c "$work/kernel.tar" > "$destination/kernel-$revision.tar.gz"
	fi
	(
		cd "$destination"
		sha256sum -- * > "$work/SHA256SUMS"
		mv "$work/SHA256SUMS" SHA256SUMS
		sha256sum -c SHA256SUMS
	)
	mv -T "$destination" "$artifacts"
}

verify_build_artifacts() {
	cd "$artifacts"
	sha256sum -c SHA256SUMS
	gzip -t modules.tar.gz
	if [ -f boot.img ]; then
		[ "$(wc -c < boot.img)" -eq 33554432 ] || fail "Signed boot.img is not 32 MiB"
		cmp -n "$(wc -c < boot-upgrade-unsigned.img)" boot-upgrade-unsigned.img boot.img
		avbtool verify_image --image boot.img
	fi
}

sign_boot_image() {
	require avbtool
	: "${AVB_KEY:?Set AVB_KEY to the path to your local RSA-2048 AVB key}"
	prepare_build_workspace
	[ ! -e "$artifacts/boot.img" ] || fail "Signed boot.img already exists"
	(verify_build_artifacts)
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
		require python3 tar gzip cpio curl sha256sum
		llvm=$(config build.toml kernel llvm)
		release=$(config build.toml kernel release)
		revision=$(config build.toml kernel commit)
		if [ "$mode" = boot ]; then
			require ssh-keygen
			read_profile
		fi
		prepare_build_workspace
		[ ! -e "$artifacts" ] || fail "Move the existing $artifacts bundle before rebuilding"
		download_inputs
		select_kernel
		build_ramdisk
		stage_build_artifacts
		;;
	sign) sign_boot_image;;
	verify|verify-preview) verify_build_artifacts;;
	*) fail "Usage: sh scripts/build.sh build|sign|verify|preview|verify-preview";;
esac
