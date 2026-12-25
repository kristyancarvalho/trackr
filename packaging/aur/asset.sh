#!/bin/sh
set -eu

version=${1:?usage: asset.sh VERSION OUTPUT_DIRECTORY [PACKAGE]}
output=$(cd "${2:?usage: asset.sh VERSION OUTPUT_DIRECTORY [PACKAGE]}" && pwd)
package=${3:-}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)

if test -z "$package"; then
  source="$work/trackr-$version.tar.gz"
  curl -fsSL -o "$source" "https://github.com/kristyancarvalho/trackr/archive/refs/tags/v$version.tar.gz"
  checksum=$(sha256sum "$source" | cut -d ' ' -f 1)
  sed -e "s/@VERSION@/$version/" -e "s/@SHA256@/$checksum/" "$here/trackr/PKGBUILD" >"$work/PKGBUILD"
  (cd "$work" && PKGDEST="$work" makepkg)
  package=$(find "$work" -maxdepth 1 -name "trackr-$version-*.pkg.tar.zst")
fi

mkdir "$work/root"
tar -xf "$package" -C "$work/root" usr
tar --sort=name --owner=0 --group=0 --numeric-owner -czf "$output/trackr-$version-x86_64.tar.gz" -C "$work/root" usr
printf '%s\n' "$output/trackr-$version-x86_64.tar.gz"
