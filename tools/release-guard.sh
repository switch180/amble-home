#!/usr/bin/env bash
# Refuses a release config whose resolved ESPHome config does not sign OTA with two trusted keys, refuse downgrades and encrypt the API.
# Usage: tools/release-guard.sh <config.yaml>   (set ESPHOME to run another esphome command, e.g. "uvx --from esphome==2026.11.0 esphome")
set -euo pipefail
f="$1"
cfg=$(${ESPHOME:-esphome} config "$f" 2>/dev/null) || { echo "$f: esphome config failed"; exit 1; }
fail() { echo "$f: $1"; exit 1; }
grep -q '^      signed_ota_verification:' <<<"$cfg" || fail "signed_ota_verification missing"
keys=$(awk '/^        verification_keys:/{f=1;next} f&&/^          - /{n++;next} {f=0} END{print n+0}' <<<"$cfg")
[ "$keys" = 2 ] || fail "expected 2 verification_keys, found $keys"
grep -q '^      enable_ota_downgrade_protection: true' <<<"$cfg" || fail "enable_ota_downgrade_protection is not true"
awk '/^api:/{f=1;next} /^[^ ]/{f=0} f&&/^  encryption:/{ok=1} END{exit !ok}' <<<"$cfg" || fail "api encryption missing"
echo "$f: signed OTA (2 keys), downgrade protection, API encryption"
