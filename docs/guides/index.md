# CopperToys

You can read a saved EasyEDA Pro project without opening the editor. Start with one question about your board, then choose the check that can answer it.

## Choose a starting point

- **Trying the tools?** [Install the tools and generate Orbit](start.md). Open the two SVG drawings and compare the copper with the board surface.
- **Have a project?** [Find your board in the saved folder](project.md). Keep the directory digest and Board UUID for the next steps.
- **Working with a coding agent?** [Ask for a read-only review](agent.md). Check the answer against the source records.

## Find a guide

| I want to… | Guide |
| --- | --- |
| Find every pad on a signal | [Trace a schematic net](schematics.md) |
| Check which rules apply before moving a part | [Inspect the layout](design.md) |
| Find breaks in copper or sharp trace junctions | [Check a saved board](inspection.md) |
| Choose where to measure a hotspot | [Compare simulations](simulation.md) |
| Review the files for an order | [Verify Gerbers, drills and assembly data](fabrication.md) |

## Follow a board through review

The [A7680C Shield](../Simcom-A7680C-Shield.md) has fixed headers, an antenna clearance and two power inputs. See how [placement and routing](design.md) affect [copper checks](inspection.md), [manufacturing outputs](fabrication.md) and [simulation results](simulation.md).

See [how project copies work](projects.md) and [what each check proves](verification.md) before editing a board. For functions and commands, use the [SDK and CLI reference](reference.md).
