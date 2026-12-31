#!/bin/zsh
set -e
cd -- "${0:A:h}/.."
.venv/bin/python Mercury源码/mysql_local.py
export MYSQL_HISTFILE=/dev/null
exec .mercury-mysql/server/bin/mysql --defaults-file="$PWD/.mercury-mysql/private/viewer.cnf" --default-character-set=utf8mb4
