#!/bin/zsh
set -eu
cd -- "${0:A:h}/.."
domain="gui/$(id -u)"
if launchctl print "$domain/local.mercury.reader" >/dev/null 2>&1; then
  launchctl kickstart -k "$domain/local.mercury.reader"
else
  launchctl bootstrap "$domain" "$PWD/MercuryAPI/local.mercury.reader.plist"
fi
