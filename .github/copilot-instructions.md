# Copilot instructions for switch180/amble-home

This repository is a fork of clwill/amble-home. It adds API encryption in transit and signed firmware updates. Most pull requests here bring upstream changes in, so the main question for every review is whether a change weakens or undoes what the fork adds. Where these instructions and `AGENTS.md` disagree, these win: `AGENTS.md` is upstream's file and describes upstream's owner and production box.

## Fork invariants: flag any change that breaks one

- **Signed updates.** `amble-home.signing.yaml` keeps `signed_ota_verification` with both public keys in `signing/` (`primary.pub.pem`, `backup.pub.pem`) as `verification_keys`, and `enable_ota_downgrade_protection: true`. Both release configs (`amble-home.yaml`, `amble-home-c6.yaml`) list it under `packages:`.
- **API encryption.** Both release configs list `encryption: !include amble-home.encryption.yaml` under `packages:`, which sets `api: encryption: {}` so Home Assistant sets each box's key on first connect. A change that drops it, or ships a fixed key, is a regression.
- **CI signing.** In `.github/workflows/firmware.yml`, the "Sign the OTA images" step signs and verifies both images and fails when `FIRMWARE_SIGNING_KEY` is missing. The manifest check runs with `--require-signed`. The tag rule accepts only `v<upstream version><two-digit fork build>` (for example v1.1.501).
- **Secret handling.** `FIRMWARE_SIGNING_KEY` is read only by that signing step, which is skipped on `pull_request` runs; pull request builds check the manifest without `--require-signed`, and every other build requires signatures. Flag any change that lets a pull request run reach the key, any other workflow or step that reads it, and any step that prints it or writes it outside `RUNNER_TEMP`.
- **pull_request_target.** `upstream-sync-ready.yml` runs with a write token on a pull request whose head is in another repository. It must keep fetching commits and reading `git log` only: flag any checkout of the head, any build, and any script or action taken from the pull request.
- **Fork identity.** The fork's identity keeps these values: `name: switch180.amble-home` in `amble-home.common.yaml`, the update feed `https://switch180.github.io/amble-home/manifest.json` in `amble-home.update.yaml`, the release links in `web/flasher/manifest.template.json`, the user agent in `components/amble/cloud.cpp`, and `CODEOWNERS = ["@switch180"]` in `components/amble/__init__.py`. Upstream changes that set these back to clwill must keep the fork's values.
- **No user data.** Mesh keys, fixture MACs, mesh addresses, fixture or box names, and anything from an `amaran.db` never appear in code, logs, tests or docs.

## Key standards

For any new key, signing scheme or protocol:
- Do not propose new Ed25519, X25519 or P-256 keys.
- For signatures, ML-DSA is the target and RSA-3072 or P-384 is the interim choice.
- For TLS key exchange, use hybrid X25519MLKEM768.

When the platform forces a non-compliant choice, say so instead of suggesting it as a default. ESPHome's API Noise handshake is an accepted exception until ESPHome offers more.

## Resolving merge conflicts with upstream

Keep upstream's change and the fork invariants above. When both edit the same lines, carry upstream's new behavior forward with the fork's values in place. Never resolve a conflict by dropping signing, encryption or the fork identity.
