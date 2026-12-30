# Find a useful first step

Match the explanation to what the user already knows. For a single term, connect it to something they can see. A schematic net says which pins should connect. A copper check tells you whether the saved board actually joins them. A trace ending inside a drill hole can look connected in a drawing.

## Starting with an idea

Ask what the board must do and what must connect to it. A battery-powered sensor and a plug-in module have different power and mechanical constraints. Focus on the unknown that could change the circuit or enclosure. Offer a brief the user can refine.

> $coppertoys Turn my requirements into a proposed circuit and list the interface and power assumptions that still need confirmation. Leave project files unchanged.

## Starting with files

A folder-based EasyEDA Pro project includes the manifest and its related files. Tell the user which saved revision and board matter for the question. A missing DESIGN.md is fine. Use the project's language and brand for deliverables, even when the conversation uses another language.

> $coppertoys Review the saved schematic and fitted parts. Flag missing footprints and interface constraints. Recommend the next layout decision. Keep the project unchanged and the editor closed.

For a preview request, explain what to look for. A connector can clear its neighbor while the plug collides. Ask to see the mating envelope on a scaled, unrouted view. A user who already supplied the target and requested the preview needs no second prompt.
