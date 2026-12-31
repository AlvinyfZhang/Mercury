#!/bin/zsh
# Finder 双击后，始终从脚本所在文件夹运行。
cd -- "${0:A:h}" || exit 1
echo "外交部条约数据库"
echo "1  打开本地目录（不联网）"
echo "2  采集前 N 条（默认 100 条）"
echo "3  采集全部栏目，复用已有文件"
echo "0  退出"
read -r 'choice?请输入序号，然后按回车 > ' || exit 0
case "$choice" in
  1) if [[ -f 条约数据/打开目录.html ]]; then
       open 条约数据/打开目录.html
     else
       echo "暂时没有本地目录，请先采集。"
     fi
     exit 0 ;;
  2) read -r 'num?目标总条数（直接回车为 100） > ' || exit 0
     opts=(--limit "${num:-100}") ;;
  3) opts=(--all) ;;
  *) exit 0 ;;
esac
if [[ ! -x .venv/bin/python ]]; then
  echo "缺少 Python 环境，请按 README.md 的安装步骤配置。"
  exit 1
fi
.venv/bin/python -u public_crawler.py "${opts[@]}"
result=$?
if (( result == 0 )); then
  echo "完成。请在「条约数据」中打开「打开目录.html」。"
else
  echo "请查看上方提示。已下载文件会保留。"
fi
exit "$result"
