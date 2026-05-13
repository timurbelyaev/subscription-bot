#!/usr/bin/env bash
# Cron: */5 * * * * /opt/manager-of-subs/deploy/update-duckdns.sh >> /var/log/duckdns.log 2>&1
set -euo pipefail

: "${DUCKDNS_TOKEN:?DUCKDNS_TOKEN is required}"
: "${DUCKDNS_SUBDOMAIN:?DUCKDNS_SUBDOMAIN is required}"

result=$(curl -s "https://www.duckdns.org/update?domains=${DUCKDNS_SUBDOMAIN}&token=${DUCKDNS_TOKEN}&ip=")
echo "$(date -u +%FT%TZ) ${DUCKDNS_SUBDOMAIN}: ${result}"

if [ "${result}" != "OK" ]; then
    exit 1
fi
