# Native Alexa color control: Pulpos

Two independent devices prevent Alexa from sending a color request to a power-only outlet:

| Alexa name | Provider | Effect |
|---|---|---|
| Pulpos | Local Matterbridge extended-color light | Static DMX RGB color, brightness, logical light on/off |
| Enchufe Pulpos | Existing Nexxt linked account | Mains power only |

`Alexa, pon los pulpos en azul` and `Alexa, set Pulpos to blue` use the native Matter light after one-time commissioning in the Alexa Android app. They do not invoke Atlas Control. The custom skill and ChatGPT capability routes remain available separately.

The outlet must already have power. Setting a color never powers an outlet. Turning off the Matter light sends DMX black; turning off **Enchufe Pulpos** cuts the Nexxt outlet. ChatGPT `lighting.power.v1` still uses target `pulpos` for mains power; `lighting.dmx.color.v1` uses the same fixture target for the separate DMX operation. No master strip, servers, network outlets, other fixtures, motion or strobe effects are exposed by this bridge.

## Runtime and release

- Official Matterbridge 3.11.5 image pinned by digest in the Dockerfile, Node 24 inside Docker. No host Node upgrade or new subscription.
- Container `inneros-atlas-matter-pulpos`, Intel LAN interface `enp2s0`, Matter port 5540, host networking for LAN mDNS/IPv6. The administrator frontend binds **127.0.0.1:8283 only**; do not publish it through Cloudflare.
- Unprivileged UID/GID 1000, all capabilities dropped, no privilege escalation, 512 MB/0.5 CPU/256 PIDs, bounded Docker logs, restart unless stopped. New service only; no HA, Atlas, DMX or Muse service restart.
- Persistent identity/fabric/state: `~/inneros/inneros_core/var/native-matter/pulpos/{.matterbridge,.mattercert,Matterbridge}`. Keep these private and back them up together. Do not start a second bridge with a cloned live fabric. Cold AMD copies are backups, not active failover.
- Existing protected bridge credential is mounted read-only from `~/.config/ambient-guardian/skill-bridge.env`. It is never embedded in the image, plugin configuration, source or logs.
- `scripts/install_atlas_matter.py` defaults to a read-only plan. Run `--apply` from a clean reviewed checkout on Intel. It builds the pinned image offline, backs up any previous stopped instance and its configuration, registers only this plugin, stops the known unpaired preflight, and starts the new container.
- `scripts/install_nexxt_power_bridge.py --apply` installs the strict worker alias support and preserves the current owner-derived endpoint map, including an authorized `Enchufe Pulpos` rename. It never reverts that map from an old inventory.

Before renaming the Nexxt endpoint, back up its private map, install the alias-aware worker, and check its exact provider endpoint ID/manufacturer/model. Rename only that endpoint via the linked account, update only its map label, then verify a fresh power reading. Never rename or remap by a fuzzy room match. The canonical endpoint ID stays unchanged.

## Validation and commissioning

CI runs Node tests against the actual pinned Matterbridge SDK without network or hardware access: RGB/xy/temperature conversion, native cluster registration and command dispatch, error propagation, no retries on uncertain writes, no power API writes, and state persistence without replay. Python tests protect exact Nexxt endpoint identity and renamed-map preservation.

Deployment health is not a completed Echo test. Check localhost `/health`, `/api/devices` (only one `ExtendedColorLight`), protected provider reachability and Docker health. Keep pairing codes and fabric keys out of public receipts. In the Alexa app on the owner's Android, add a Matter device using the bridge QR/code while on the home LAN. Select a compatible Echo (the installed Echo Dot 3rd/4th generation devices support Matter over Wi-Fi). Then speak the native blue command, correlate the new `matter-pulpos-*` Atlas command receipt, verify the outlet did not change, and obtain physical color confirmation.

Desired Matter state means the last DMX command acknowledged by Atlas, not an optical sensor reading. Other DMX control channels can change the fixture without updating this bridge's desired-state cache. Availability requires fresh Nexxt power ON plus a reachable engine. Unsupported effects are not advertised as implemented.

## Rollback

Stop **only** `inneros-atlas-matter-pulpos` to disable the new native endpoint. The existing Nexxt power and Atlas/ChatGPT DMX routes continue independently. Preserve the stopped data directory and pairing keys. For a failed update, move the stopped new data aside, restore the backup `data` directory and recreate this container with the previous image and recorded arguments from private `container-private.json`; never run old and new fabrics simultaneously. Validate health and existing commands before resuming.

If reverting the outlet name, use the same exact endpoint ID to restore its previous friendly name and atomically restore its backed-up private map. Verify a fresh read afterward. Do not delete devices, unlink vendor accounts, reset outlets or erase commissioned fabric storage.
