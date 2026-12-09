#!/bin/sh
# SPDX-License-Identifier: MIT
# Build a fresh Debian ARM64 userspace archive; never install it on a device.
set -eu

usage() {
    printf '%s\n' 'Usage: sh tools/build-debian-arm64-lab-root.sh OUTPUT.tar' \
        'Requires a native ARM64 Debian-family host, mmdebstrap and working user namespaces.' \
        'Creates a new archive only; no device, kernel, bootloader or host configuration changes.'
}

if [ "$#" -eq 1 ] && [ "$1" = "--help" ]; then
    usage
    exit 0
fi
if [ "$#" -ne 1 ]; then
    usage >&2
    exit 2
fi
case "$1" in
    *.tar) ;;
    *) printf '%s\n' 'Output must end in .tar' >&2; exit 2 ;;
esac
if [ "$(dpkg --print-architecture)" != arm64 ] || [ "$(uname -m)" != aarch64 ]; then
    printf '%s\n' 'Use a native ARM64 Debian-family build host.' >&2
    exit 2
fi
if [ "$(id -u)" -eq 0 ]; then
    printf '%s\n' 'Run as an ordinary user with working user namespaces.' >&2
    exit 2
fi
command -v mmdebstrap >/dev/null
output_dir=$(cd -- "$(dirname -- "$1")" && pwd -P)
output="$output_dir/$(basename -- "$1")"
if [ -e "$output" ] || [ -L "$output" ]; then
    printf '%s\n' 'Refusing to replace an existing output.' >&2
    exit 2
fi

umask 077
work=$(mktemp -d "$output_dir/.debian-ane-root.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# Build from the distribution archive, not a copy of a personalized root.
# SSH identities, networking and board-matched kernel modules are deliberately
# left to the operator's existing distribution/boot integration.
packages=systemd-sysv,dbus,ca-certificates,git,build-essential,pkg-config,libdrm-dev,python3,python3-numpy,python3-venv,iproute2,ethtool,ccache
mmdebstrap --mode=unshare --architectures=arm64 --variant=minbase \
    --include="$packages" trixie "$work/rootfs.tar" \
    https://deb.debian.org/debian

test -s "$work/rootfs.tar"
tar -tf "$work/rootfs.tar" > "$work/contents.txt"
# Publish without overwriting even if a destination appeared during the build.
ln -T -- "$work/rootfs.tar" "$output"
sha256sum -- "$output"
printf '%s\n' 'DEBIAN_ARM64_ROOT_ARCHIVE_CREATED (not a boot or ANE qualification)'
