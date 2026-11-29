# Nexxt individual outlet power via the linked Alexa account

This provider uses the existing Home Assistant Alexa session to control only
owner-mapped individual decorative outlets. No Nexxt password, Amazon cookie or
token is copied out of the Home Assistant container. The official Tuya QR flow
remains separate from the Nexxt OEM account; this does not claim a native Nexxt
Home Assistant integration or local/offline Nexxt control.

## Independent operations

- `lighting.power.v1`: explicit on/off, fresh provider preflight, exact outlet
  identity, one power mutation, fresh state verification. Never calls DMX.
- `lighting.dmx.color.v1` / `lighting.dmx.scene.v1`: color/effects only. Never
  energizes a Nexxt or Kasa outlet. Power observations may warn that a fixture
  is off; observing does not authorize an implicit power change.

Initial owner mapping: Pulpos, Tachos Negros, Mini Lasers, Toma TV 01 (Holo
Fan01), Toma TV 02 (Holo Fan02). Endpoint IDs remain in a private map inside
Home Assistant. Master strips, servers, cameras, network and unrelated outlets
are excluded. Duplicate IDs, changed labels/manufacturer/model, unknown targets,
arbitrary endpoints/API operations and stale/unreachable states fail closed.

Cached cloud state is not current device telemetry. Queries require
`maxAgeInMillis:0` and `latencyTolerance:HIGH`; both power/reachability samples
must be fresh. A real inspection found a cached ON sample from the previous day
while a new sample returned OFF. A successful request alone is never reported
as verified power or verified physical illumination.

## Installation and recovery

After an authenticated, read-only discovery of the linked owner's Nexxt devices,
`scripts/install_nexxt_power_bridge.py --apply` writes a protected per-outlet map
in HA and a SHA-pinned worker receipt in
`inneros_core/var/atlas-lighting-mcp/nexxt-power.json`. It sends no power commands,
does not reset/pair devices and does not restart Home Assistant.

The backend executes only the installed, hash-verified program inside the
existing HA container, with a fixed Docker argv and a small typed JSON request
on stdin. No shell or arbitrary user code/API request is accepted. Runtime
source and configuration survive normal fleet sync and service restart.

Deploy the Atlas backend files with backups and restart only
`inneros-ambient-guardian-demo.service`. The MCP adapter and Alexa gateway reuse
the existing typed power path and owner checks; they do not require new tools,
new API keys or re-linking. Source/receipt/map backups support rollback.
Disabling/removing the provider receipt disables this delegation without
affecting Kasa. The test suite explicitly disables real-home provider manifests,
including server objects constructed before pytest fixtures run.

Nexxt via Alexa needs internet and the existing Alexa session. Session/provider
failure is reported as unavailable; Kasa status and DMX remain independent.
No billing, external model inference or voice/text command processing is used
by this fixed power operation.
