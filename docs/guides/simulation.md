# Compare RF and thermal simulations

Decide what you want to compare before running a solver. For a routing change, compare fields at the same frequency. For a power change, compare temperatures at the same ambient temperature.

## Follow an RF feed

![Simulated electric field at three frequencies](../images/a7680c-shield-field.png)

The experimental openEMS adapter needs a separate solver. Start with a [reference transmission line](../../packages/coppertoys_openems/README.md#try-a-reference-line). Keep the drive, port order and color scale fixed when comparing layouts.

Record the stackup, terminations and mesh settings with each run. If a finer mesh changes the conclusion, report the difference before choosing a layout.

The [A7680C feed](../Simcom-A7680C-Shield.md#rf-feed-and-usb) ends at open antenna pads. Field maps help locate concentrations along this path. Antenna efficiency and USB compliance require separate tests.

## Compare thermal loads

The managed installation includes the thermal solver dependencies except on Linux ARM64, which supports conversion only. Run the [Orbit thermal example](../Orbit.md#which-part-gets-hottest). With a fixed 0.81 W load, moving one active channel across the board lowered the simulated peak from 108.1 °C to 92.6 °C. Check energy balance and boundary conditions before comparing peaks.

Keep the board orientation, cooling conditions and color scale consistent. Record the hottest component as well as the peak value. A change in the location of the peak can affect which part you measure first.

On the [A7680C Shield](../Simcom-A7680C-Shield.md#where-does-the-heat-go), changing the supply path shifts the predicted hotspot from U1 to D10. Use the result to choose probe locations, then measure the actual hardware.
