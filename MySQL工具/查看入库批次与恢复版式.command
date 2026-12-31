#!/bin/zsh
set -eu
cd -- "${0:A:h}/.."
exec .venv/bin/python MySQL工具/history.py
