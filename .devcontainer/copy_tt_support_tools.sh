#! /bin/sh
# Based on the Tiny Tapeout GF Verilog template (Apache-2.0).
# Modified: no "git pull", so the pinned tt-support-tools commit from the
# Dockerfile is kept (see docs/decisions.md, D-002).

if [ ! -L tt ] && [ ! -d tt ]; then
    cp -R /ttsetup/tt-support-tools tt
fi
