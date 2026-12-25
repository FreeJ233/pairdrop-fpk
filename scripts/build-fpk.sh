#!/bin/bash
# 本地构建脚本（Linux / macOS / WSL）；Windows 可直接用 GitHub Actions。
# 用法:
#   PAIRDROP_VERSION=v1.11.5 ./scripts/build-fpk.sh arm64
#   PAIRDROP_VERSION=v1.11.5 ./scripts/build-fpk.sh x86_64
set -euo pipefail

ARCH="${1:-arm64}"
PAIRDROP_VERSION="${PAIRDROP_VERSION:-v1.11.5}"
NODE_VERSION="${NODE_VERSION:-v24.24.0}"
PKG_VERSION="${PAIRDROP_VERSION#v}"

case "${ARCH}" in
    arm64)  PLATFORM=arm; NODE_ARCH=arm64 ;;
    x86_64) PLATFORM=x86; NODE_ARCH=x64 ;;
    *) echo "Unsupported arch: ${ARCH} (use arm64 or x86_64)" >&2; exit 1 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

cd "${WORK}"
echo "==> Downloading PairDrop ${PAIRDROP_VERSION} source"
curl -fsSL -o pairdrop.tar.gz \
    "https://github.com/schlagmichdoch/PairDrop/archive/refs/tags/${PAIRDROP_VERSION}.tar.gz"
tar -xzf pairdrop.tar.gz
SRC="${WORK}/PairDrop-${PKG_VERSION}"

# 兼容性修正：ua-parser-js 2.x 的 ESM 入口只有具名导出 UAParser，上游默认导入在 Node 24 下会报
# "does not provide an export named 'default'"；改为具名导入（上游修复后此替换自动不生效）。
sed -i 's|import parser from "ua-parser-js";|import { UAParser as parser } from "ua-parser-js";|' "${SRC}/server/peer.js"

echo "==> Installing production dependencies (pure JS)"
(cd "${SRC}" && npm ci --omit=dev --ignore-scripts --no-audit --no-fund)

echo "==> Downloading Node.js ${NODE_VERSION} (linux-${NODE_ARCH})"
curl -fsSL -o node.tar.xz \
    "https://nodejs.org/dist/${NODE_VERSION}/node-${NODE_VERSION}-linux-${NODE_ARCH}.tar.xz"
tar -xJf node.tar.xz

echo "==> Staging FPK project"
mkdir -p fpk
cp -r "${ROOT}/fpk/." fpk/
mkdir -p fpk/app/bin fpk/app/pairdrop
cp -r "${SRC}/server" "${SRC}/public" "${SRC}/package.json" "${SRC}/package-lock.json" "${SRC}/LICENSE" fpk/app/pairdrop/
cp -r "${SRC}/node_modules" fpk/app/pairdrop/node_modules
cp "${WORK}/node-${NODE_VERSION}-linux-${NODE_ARCH}/bin/node" fpk/app/bin/node
chmod 755 fpk/app/bin/node

sed -i -E "s/^version[[:space:]]*=.*/version = ${PKG_VERSION}/" fpk/manifest
sed -i -E "s/^platform[[:space:]]*=.*/platform = ${PLATFORM}/" fpk/manifest
sed -i -E "s/^changelog[[:space:]]*=.*/changelog = 基于 PairDrop ${PAIRDROP_VERSION} 上游源码适配 fnOS，内置 Node.js ${NODE_VERSION} 运行时（${PLATFORM}）。/" fpk/manifest

echo "==> Downloading fnpack"
if [ -n "${FNPACK_KEY:-}" ] && [ -n "${FNPACK_CERT:-}" ]; then
    curl -fsSL -o fnpack https://static2.fnnas.com/fnpack/fnpack-1.3.4-linux-amd64
    chmod +x fnpack
    SIGN_ARGS=(--key "${FNPACK_KEY}" --cert "${FNPACK_CERT}")
else
    curl -fsSL -o fnpack https://static2.fnnas.com/fnpack/fnpack-1.2.3-linux-amd64
    chmod +x fnpack
    SIGN_ARGS=()
fi

echo "==> Building FPK"
./fnpack build -d fpk "${SIGN_ARGS[@]}"
FPK_NAME="pairdrop-${PLATFORM}-${PKG_VERSION}.fpk"
if [ -f pairdrop.fpk ]; then
    mv pairdrop.fpk "${ROOT}/${FPK_NAME}"
else
    mv fpk/pairdrop.fpk "${ROOT}/${FPK_NAME}"
fi
(cd "${ROOT}" && sha256sum "${FPK_NAME}" > "${FPK_NAME}.sha256")
echo "==> Done: ${ROOT}/${FPK_NAME}"
