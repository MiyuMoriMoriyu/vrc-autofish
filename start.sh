#!/bin/sh
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || ./setup.sh || exit 1
mkdir -p logs
if ! .venv/bin/python run.py 2>logs/error.log; then
    echo "Fish Bot closed with an error. If it keeps happening, report it at github.com/MiyuMoriMoriyu/vrc-autofish/issues with a screenshot of this:"
    tail -n 25 logs/error.log
    exit 1
fi
