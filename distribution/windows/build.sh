#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(cd "$1" && pwd)
export NSISDIR="$work/tmp/makensis/3.13/share/nsis"
nsis="$NSISDIR/Bin/makensis"
mkdir -p "$work/final"
pids=()
for arch in x86_64 aarch64; do
    if [ "$arch" = x86_64 ]; then
        args=(-DNAME=x64 "-DOSNAME=Windows 10/11 x64")
    else
        args=(-DARM -DNAME=ARM64-x64compat "-DOSNAME=Windows 11 ARM64")
    fi
    "$nsis" -V2 "-DWORK=$work" "-DCPU=$arch" "${args[@]}" distribution/windows/installer.nsi &
    pids+=("$!")
done
for job in "${pids[@]}"; do wait "$job"; done
