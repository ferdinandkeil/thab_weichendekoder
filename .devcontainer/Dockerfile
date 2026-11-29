# Based on the Tiny Tapeout GF Verilog template (Apache-2.0),
# https://github.com/TinyTapeout/ttgf-verilog-template
# Modified for this project (see docs/decisions.md, D-002):
#   - Icarus Verilog 13.0 from the Tiny Tapeout build (as in the GL test action)
#     instead of the Ubuntu package
#   - tt-support-tools pinned to the commit used by the GF 26e shuttle repo
#   - LibreLane 3.0.14 (as used by tt-gds-action for gf180mcuD) instead of 2.4.2
#   - project Python dependencies from requirements.txt
#   - Node.js and wavedrom-cli for the timing diagrams (D-009)

ARG VARIANT=ubuntu-24.04
FROM mcr.microsoft.com/vscode/devcontainers/base:${VARIANT}

ENV DEBIAN_FRONTEND=noninteractive
ENV PDK_ROOT=/home/vscode/ttsetup/pdk
ENV PDK=gf180mcuD

# Pinned tool versions
ARG IVERILOG_VERSION=13.0
ARG TT_SUPPORT_TOOLS_COMMIT=0922544e6c7f6126047c3fba720b0437fa32a1b8
ARG LIBRELANE_VERSION=3.0.14
ARG NODE_VERSION=22.23.5
ARG NODE_SHA256=cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8

RUN apt update
RUN apt install -y gtkwave python3 python3-pip python3-venv python3-tk python-is-python3 libcairo2 verilator libpng-dev libqhull-dev wget

# Icarus Verilog (same build as tt-gds-action/gl_test)
RUN wget -q -O /tmp/iverilog.deb https://github.com/TinyTapeout/iverilog/releases/download/v${IVERILOG_VERSION}/iverilog_${IVERILOG_VERSION}-1_amd64.deb && \
    apt install -y /tmp/iverilog.deb && \
    rm /tmp/iverilog.deb

# Node.js from the official release tarball, checksum verified
RUN wget -q -O /tmp/node.tar.xz https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz && \
    echo "${NODE_SHA256}  /tmp/node.tar.xz" | sha256sum -c - && \
    tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1 && \
    rm /tmp/node.tar.xz

# Clone tt-support-tools at a fixed commit
RUN mkdir -p /ttsetup
RUN git clone https://github.com/TinyTapeout/tt-support-tools /ttsetup/tt-support-tools && \
    git -C /ttsetup/tt-support-tools checkout --detach ${TT_SUPPORT_TOOLS_COMMIT}

COPY requirements.txt /ttsetup/requirements.txt
COPY test/requirements.txt /ttsetup/test/requirements.txt
COPY .devcontainer/copy_tt_support_tools.sh /ttsetup

RUN python -m venv /ttsetup/venv
RUN /ttsetup/venv/bin/pip install -r /ttsetup/requirements.txt -r /ttsetup/tt-support-tools/requirements.txt

# Install verible (for formatting)
RUN umask 022 && \
    curl -L https://github.com/chipsalliance/verible/releases/download/v0.0-4023-gc1271a00/verible-v0.0-4023-gc1271a00-linux-static-x86_64.tar.gz | \
    tar zxf - -C /usr/local --strip-components=1 && \
    chmod 755 /usr/local/bin

# Install LibreLane
RUN /ttsetup/venv/bin/pip install librelane==${LIBRELANE_VERSION}

# Diagram tools (wavedrom-cli), versions pinned in package-lock.json
COPY package.json package-lock.json /ttsetup/node/
RUN cd /ttsetup/node && npm ci --no-audit --no-fund
ENV PATH="/ttsetup/node/node_modules/.bin:${PATH}"
