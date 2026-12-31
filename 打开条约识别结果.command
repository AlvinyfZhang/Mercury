#!/bin/zsh
cd -- "${0:A:h}" || exit 1
if [[ -d "条约数据/附件" ]]; then
    open -a "$PWD/Mercury.app" "$PWD/条约数据/附件"
else
    open "$PWD/Mercury.app"
fi
