#!/bin/zsh
set -eu
cd -- "${0:A:h}/.."
exec .venv/bin/python MercuryAPI/server.py
