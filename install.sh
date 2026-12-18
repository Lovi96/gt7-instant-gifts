#!/bin/sh
# GT7 Instant Gifts
#   install:   ./install.sh "/path/to/RyGT"
#   uninstall: ./install.sh "/path/to/RyGT" uninstall
#   status:    ./install.sh "/path/to/RyGT" status
cd "$(dirname "$0")" && exec python3 instant_gifts.py "${2:-install}" "$1"
