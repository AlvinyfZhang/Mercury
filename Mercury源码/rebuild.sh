#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${MERCURY_BUILD:?Set MERCURY_BUILD to the prepared workspace described in Mercury源码/开发说明.md}"
exec bash distribution/mac/build.sh "${1:-$(uname -m)}"
