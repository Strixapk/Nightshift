#!/bin/zsh
cd -- "${0:A:h}" || exit
exec /usr/bin/python3 -B nightshift.py "$@"
