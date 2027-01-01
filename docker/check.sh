#!/bin/sh
# Build the image for one HA version and check that it gives the same runs as
# a reference recorded elsewhere.
#   docker/check.sh <ha version> <home> <scenarios> <reference dir> [<where to keep the runs>]
set -eu
cd "$(dirname "$0")/.."
version=$1 home=$2 scenarios=$3 reference=$4
if [ -n "${5:-}" ]; then
  mkdir -p "$5"
  out=$(cd "$5" && pwd)
else
  out=$(mktemp -d "${TMPDIR:-/tmp}/crashtest.XXXXXX")
fi
docker build -q --build-arg "HA_VERSION=$version" -f docker/Dockerfile -t "crashtest-home:$version" .
# Some scenarios are red on purpose: the comparison is the verdict here.
docker run --rm --network none -v "$PWD:/work:ro" -v "$out:/out" "crashtest-home:$version" \
  run "$home" "$scenarios" --record /out | grep -E '^(PASS|FAIL|warning)|passed|ERROR' || true
docker run --rm --network none -v "$PWD:/work:ro" -v "$out:/out:ro" --entrypoint python3 "crashtest-home:$version" \
  docker/compare.py "$reference" /out
