# Orbit radio board

This example prefers single-side assembly and 0402 or 0201 passives. Prefer compact placement with access to programming and power test points. Keep a continuous ground reference under the USB pair and RF feed. Use power copper where appropriate and limit the switching node area. The 90 ohm target applies across the USB pair. Confirm the vendor stack and all special net names before use.

Review the unrouted board before routing. Show the mating direction of connector J1 and access to button SW1. Keep both fixed in the accepted placement. Propose any passive adjustment limits in the preview.

## PCB design targets

- `@easyeda/pcb.json`
- `@easyeda/rules.json`
- `@easyeda/stackup.json`

These are design targets. Verify the effective project rules, physical stack and order options separately.
