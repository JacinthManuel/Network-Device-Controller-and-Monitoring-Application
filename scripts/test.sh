#!/usr/bin/env bash
# Runs every automated test suite inside Docker (nothing needs to be installed on the Mac).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== Building images"
docker build -q -t wlan-controller:test -f controller/Dockerfile . > /dev/null
docker compose build device1 > /dev/null

echo "== Controller tests: unit and gRPC integration"
docker run --rm \
  -e PIP_DISABLE_PIP_VERSION_CHECK=1 \
  -v "$PWD/controller/tests:/srv/tests" -v "$PWD/controller/pytest.ini:/srv/pytest.ini" \
  wlan-controller:test \
  sh -c "pip install -q --root-user-action=ignore pytest==8.3.4 httpx==0.28.1 && python -m pytest -q"

echo "== Device tests"
docker run --rm \
  -e PIP_DISABLE_PIP_VERSION_CHECK=1 \
  -v "$PWD/device/tests:/srv/tests" \
  wlan-device:latest \
  sh -c "pip install -q --root-user-action=ignore pytest==8.3.4 && python -m pytest -q tests"

echo "== All test suites passed"
