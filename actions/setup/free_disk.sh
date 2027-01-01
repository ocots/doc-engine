#!/usr/bin/env bash
# Free the disk of a runner of GitHub: remove the large tools that its image has and that no
# build uses. Lean with Mathlib (7 GB) and the tools of the practical works do not fit otherwise.
#
#     free_disk.sh ROOT      / in the CI; a temporary folder in the tests
#
# Prints the free space before and after. It refuses to run anywhere but on a runner hosted by
# GitHub, which is thrown away after the job: on another machine, these tools are somebody's.
# The variables of GitHub are not enough, as a terminal may have them: to touch the real disk,
# the machine must also be a Linux one, and its user the one of the runners.
set -euo pipefail

refuse() {
  echo "free_disk.sh: only on a runner hosted by GitHub ($1): nothing was removed" >&2
  exit 1
}

[ "${GITHUB_ACTIONS:-}" = true ] || refuse "GITHUB_ACTIONS is not true"
[ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] || refuse "RUNNER_ENVIRONMENT is not github-hosted"
root=$(cd "${1:?usage: free_disk.sh ROOT}" && pwd -P)
root=${root%/}
root=${root%/}  # bash keeps // as it is
if [ -z "$root" ]; then
  [ "$(uname)" = Linux ] || refuse "not Linux"
  [ "$(id -un)" = runner ] || refuse "the user is not runner"
fi

df -h "$root/"
# .NET, Android, Haskell, Swift, CodeQL
for folder in usr/share/dotnet usr/local/lib/android opt/ghc usr/local/.ghcup usr/share/swift \
  opt/hostedtoolcache/CodeQL; do
  if [ -e "$root/$folder" ]; then
    echo "removing /$folder"
    sudo rm -rf "$root/$folder"  # most of them belong to root
  fi
done
df -h "$root/"
