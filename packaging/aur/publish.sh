#!/bin/sh
set -eu

version=${1:?usage: publish.sh VERSION}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

curl -fsSL -o "$work/source.tar.gz" "https://github.com/kristyancarvalho/trackr/archive/refs/tags/v$version.tar.gz"
checksum=$(sha256sum "$work/source.tar.gz" | cut -d ' ' -f 1)
curl -fsSL -o "$work/binary.tar.gz" "https://github.com/kristyancarvalho/trackr/releases/download/v$version/trackr-$version-x86_64.tar.gz"
binary_checksum=$(sha256sum "$work/binary.tar.gz" | cut -d ' ' -f 1)

publish() {
  git -c init.defaultBranch=master clone -q "ssh://aur@aur.archlinux.org/$1.git" "$work/$1"
  sed -e "s/@VERSION@/$version/" -e "s/@SHA256@/$2/" "$here/$1/PKGBUILD" >"$work/$1/PKGBUILD"
  cd "$work/$1"
  makepkg --printsrcinfo >.SRCINFO
  git add PKGBUILD .SRCINFO
  if git diff --cached --quiet; then
    printf '%s %s is already published.\n' "$1" "$version"
    return 0
  fi
  git commit -qm "release $version"
  git push -q origin HEAD:master
  printf 'Published %s %s.\n' "$1" "$version"
}

publish trackr-server "$checksum"
publish trackr "$checksum"
publish trackr-bin "$binary_checksum"
