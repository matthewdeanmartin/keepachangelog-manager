#!/usr/bin/env bash
# Install the newest npm: Node 26 still ships npm 11, and npm 12 blocks dependency install scripts by default.
# To upgrade, copy the version and dist.integrity (without "sha512-") from https://registry.npmjs.org/npm/latest
set -euo pipefail
version=12.2.3
sha512='ovmNRRe76Jvcp1E6iOePQ6H9Zr4XMOrqgfaeGNhtRvP3XSl2Lo/a9C1N5/jRlLLrsqCem/omgGdZHpZ5a6yn1Q=='

cd "$(mktemp -d)"
curl -fsSL --retry 3 "https://registry.npmjs.org/npm/-/npm-$version.tgz" -o npm.tgz
actual=$(openssl dgst -sha512 -binary npm.tgz | base64 | tr -d '\r\n')
if [ "$actual" != "$sha512" ]; then
  echo "npm $version does not match its pinned hash" >&2
  exit 1
fi
npm install --global --no-audit --no-fund ./npm.tgz
npm --version
