#!/bin/zsh
set -e
cd -- "${0:A:h}/.."
.venv/bin/python Mercury源码/mysql_local.py stop
