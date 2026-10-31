#!/bin/sh
cd "$(dirname "$0")" || exit 1

if ! python3 -c "import sys, tkinter, venv, ensurepip; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
    echo "Fish Bot needs Python 3.10 or newer with Tk and venv. Install them, then run ./start.sh again:"
    echo "  Ubuntu, Debian, Mint, Pop!_OS:  sudo apt install python3-tk python3-venv"
    echo "  Fedora:                         sudo dnf install python3-tkinter"
    echo "  Arch, Manjaro, EndeavourOS:     sudo pacman -S python tk"
    exit 1
fi

rm -rf .venv
if python3 -m venv .venv && .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt; then
    if .venv/bin/python -c "import tkinter, cv2, numpy; from fishbot import xutil" 2>/dev/null; then
        echo "Setup done."
        exit 0
    fi
    echo "Fish Bot needs the X11 and XTest libraries. Install them, then run ./start.sh again:"
    echo "  Ubuntu, Debian, Mint, Pop!_OS:  sudo apt install libx11-6 libxtst6"
    echo "  Fedora:                         sudo dnf install libX11 libXtst"
    echo "  Arch, Manjaro, EndeavourOS:     sudo pacman -S libx11 libxtst"
fi
rm -rf .venv
echo "Setup failed."
exit 1
