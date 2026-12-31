#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
export BLOOD_OFFLINE=1
blood --frozen check
blood --frozen lint
blood --frozen test
