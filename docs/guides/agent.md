# Review a board with a coding agent

Start with a question you can check against the saved files. Keep the first review read-only.

## Install the Skill

Complete the [managed installation](start.md) first. Run this command once to link both `coppertoys` and `coppertoys-help`. Open a new session in Codex or another client that reads `~/.agents/skills`.

```sh
coppertoys skill install
```

## Ask for guidance

Choose a starting point.

- `$coppertoys-help I have an enclosure and a schematic. Guide me through layout one decision at a time.`
- `$coppertoys-help Explain this saved report. What is still unknown if PCB DRC passed?`
- `$coppertoys-help Review this saved project without changes. What should I check before routing?`

You can ask the guide to explain a term, skip to a particular decision or show what remains unverified. To start work, say what the agent may do. For example, “Prepare an unrouted placement view with the cable fitted. Keep routing on hold.” You can continue in the same conversation. If you already know what you want, use the execution Skill directly.

## Try a read-only review

Give the agent the manifest path, Board UUID and net name. For the [Orbit example](../Orbit.md), try this prompt.

> Use CopperToys to read the saved Orbit folder. Report the directory digest, board ID and endpoints of CH06. Show the source records. Keep the review read-only and leave the editor closed.

Expect U1 pin 6 and R6 pin 1. To check the answer yourself, set [the manifest path and Board UUID](project.md) for Orbit and run the same query in Bash.

```sh
coppertoys native-index --path "$MANIFEST" --board "$BOARD" --net CH06
```

Compare each entry in `pins` with the agent's answer. Check the component reference, pin and the file and line number under `source`. If an endpoint is missing, confirm the project revision before asking the agent to explain the difference.

## Before an edit

Ask for a plan that names the affected parts, constraints and checks. Review it before authorizing any changes. Keep the original, online projects and open user windows untouched. See [native operation limits](inspection.md#native-operation-limits).

## Report a problem

Run `coppertoys feedback bug` to print a local template. Replace project data with a small synthetic example. Review the title and body before approving any public submission. See [feedback and privacy](../GettingStarted.md#give-feedback).
