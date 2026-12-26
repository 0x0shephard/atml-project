#!/usr/bin/env bash
# Launch one R1-7B job on Kaggle's two T4s.
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "usage: bash kaggle/run-7b.sh <kaggle-username> <one group from docs/scale-7b.md>" >&2
  exit 2
fi

case "$2" in
  smoke-baseline|smoke-rtn-w4|smoke-awq-w3|smoke-awq-w4|smoke-awq-w3-ind)
    jobfile=scale-smoke.yaml
    hours=2
    ;;
  baseline|rtn-w4|rtn-w3|awq-w4|awq-w3|awq-w3-ind|wanda-50|asvd-r95|\
  forced-baseline|forced-rtn-w4|forced-rtn-w3|forced-awq-w4|forced-awq-w3|forced-awq-w3-ind|forced-wanda-50|forced-asvd-r95)
    jobfile=scale-7b.yaml
    hours=8
    ;;
  *)
    echo "Unknown 7B group '$2'. See docs/scale-7b.md for valid groups." >&2
    exit 2
    ;;
esac

KERNEL=${KERNEL:-crs-r1-7b} HOURS="$hours" POST_HOURS=0 \
  exec bash "$(dirname "$0")/push.sh" "$1" "$jobfile" "$2"
