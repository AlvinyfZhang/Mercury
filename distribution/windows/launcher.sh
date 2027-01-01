#!/bin/bash
set -eu
work="$(cd "$1" && pwd)"
export ZIG_GLOBAL_CACHE_DIR="$work/tmp/zig-cache"
export ZIG_LOCAL_CACHE_DIR="$work/tmp/localcache"
for t in x86_64 aarch64; do
   "$work/tmp/tooling/ziglang/zig" cc -target "$t-windows-gnu" -Os -s -municode -mwindows distribution/windows/launcher.c -o "$work/win/Mercury-$t.exe"
done
