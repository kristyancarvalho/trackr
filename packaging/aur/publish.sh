#!/bin/sh
set -eu

version=${1:?usage: publish.sh VERSION}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

curl -fsSL -o "$work/source.tar.gz" "https://github.com/kristyancarvalho/trackr/archive/refs/tags/v$version.tar.gz"
checksum=$(sha256sum "$work/source.tar.gz" | cut -d ' ' -f 1)

git -c init.defaultBranch=master clone -q ssh://aur@aur.archlinux.org/trackr.git "$work/aur"
sed -e "s/@VERSION@/$version/" -e "s/@SHA256@/$checksum/" "$here/PKGBUILD" >"$work/aur/PKGBUILD"

cd "$work/aur"
makepkg --printsrcinfo >.SRCINFO
git add PKGBUILD .SRCINFO
if git diff --cached --quiet; then
  printf 'trackr %s is already published.\n' "$version"
  exit 0
fi
git commit -qm "release $version"
git push -q origin HEAD:master
printf 'Published trackr %s.\n' "$version"
