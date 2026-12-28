# Review a board with a coding agent

Start with a question you can check against the saved files. Keep the first review read-only.

## Install the Skill

Complete the [managed installation](start.md) first. Then link the bundled Skill and open a new Codex session or another client that reads `~/.agents/skills`.

```sh
coppertoys skill install
```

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
