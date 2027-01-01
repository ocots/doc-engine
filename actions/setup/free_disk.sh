#!/usr/bin/env bash
# Free the disk of a runner of GitHub: remove the large tools that its image has and that no
# build uses. Lean with Mathlib (7 GB) and the tools of the practical works do not fit otherwise.
#
#     free_disk.sh ROOT      / in the CI; a temporary folder in the tests
#
# Prints the free space before and after. It refuses to run anywhere but on a runner hosted by
# GitHub, which is thrown away after the job: on another machine, these tools are somebody's.
set -euo pipefail

if [ "${RUNNER_ENVIRONMENT:-}" != github-hosted ]; then
  echo "free_disk.sh: only on a runner hosted by GitHub" >&2
  exit 1
fi
root=${1:?usage: free_disk.sh ROOT}
root=${root%/}

delete=(rm -rf)
[ -w "$root/usr/share" ] || delete=(sudo rm -rf)

df -h "$root/"
# .NET, Android, Haskell, Swift, CodeQL
for folder in usr/share/dotnet usr/local/lib/android opt/ghc usr/local/.ghcup usr/share/swift \
  opt/hostedtoolcache/CodeQL; do
  if [ -e "$root/$folder" ]; then
    echo "removing /$folder"
    "${delete[@]}" "$root/$folder"
  fi
done
df -h "$root/"
