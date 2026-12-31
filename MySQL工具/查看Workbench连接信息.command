#!/bin/zsh
set -e
cd -- "${0:A:h}/.."
.venv/bin/python Mercury源码/mysql_local.py
echo "连接方式 Local Socket / Pipe，协议 MySQL Classic"
echo "用户名 mercury_viewer（只读）"
echo "默认库 mercury_store，示例库 mercury_fixture"
echo "Socket 路径 $PWD/.mercury-mysql/run/db.sock"
read -r 'confirm?是否复制只读密码到本机剪贴板？仅在需要登录时输入 y，再按回车 > ' || exit 0
if [[ "$confirm" == y ]]; then
  .venv/bin/python -c 'from pathlib import Path;import re,sys; sys.stdout.write(re.search(r"^password=(.+)$",Path(".mercury-mysql/private/viewer.cnf").read_text(),re.M)[1])' | /usr/bin/pbcopy
  echo "只读密码已复制。请粘贴进 Workbench 后按回车清空剪贴板。"
  read -r || exit 0
  /usr/bin/pbcopy < /dev/null
fi
