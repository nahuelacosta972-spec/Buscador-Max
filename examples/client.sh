#!/usr/bin/env sh
set -eu
: "${BM_BASE_URL:?Configure outside source}"
: "${BM_API_KEY:?Configure outside source}"
# Pass sensitive headers via stdin rather than exposing the key in command arguments.
printf 'header = "Authorization: Bearer %s"\n' "$BM_API_KEY" |
  curl --config - --fail-with-body --silent --show-error --max-time 60 \
    --header 'Content-Type: application/json' \
    --data '{"name":"Champú de ejemplo","profile":"belleza","attributes":{"volume":"1 litro"}}' \
    "${BM_BASE_URL%/}/api/v1/products/search"
