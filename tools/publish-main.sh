#!/usr/bin/env bash
# Publish only a verified archive.
set -euo pipefail
channel=${BUILD_CHANNEL:-main}
[[ "$GITHUB_REPOSITORY" == chihosin/coppertoys && "$GITHUB_REF" == refs/heads/main ]]
case "$channel" in
    main) [[ "$GITHUB_EVENT_NAME" == workflow_run ]] ;;
    nightly) [[ "$GITHUB_EVENT_NAME" == schedule || "$GITHUB_EVENT_NAME" == workflow_dispatch ]] ;;
    *) exit 2 ;;
esac
# A retry of just this job still has the snapshot from the original attempt.
files=("$channel"-*.zip)
[[ ${#files[@]} == 1 ]]
file=${files[0]}
LABEL=${file%.zip}
[[ "$LABEL" =~ ^$channel-$GITHUB_RUN_NUMBER-([1-9][0-9]*)-$SOURCE_SHA$ ]]
attempt=${BASH_REMATCH[1]}
(( attempt <= GITHUB_RUN_ATTEMPT ))
digest=$(sha256sum "$file" | cut -d' ' -f1)
check_head() {
    local tip
    tip=$(gh api "repos/$GH_REPO/commits/main" --jq .sha)
    if [[ "$tip" != "$SOURCE_SHA" ]]; then
        echo "Superseded by another main push."
        exit 0
    fi
}
if [[ "$channel" == main ]]; then check_head; fi
manifest=$(unzip -p "$file" manifest.json)
version=$(jq -er --arg label "$LABEL" 'select(.id == $label and .schema == 1) | .version | strings' <<< "$manifest")
built_at=$(jq -er '.built_at | strings' <<< "$manifest")
cat > notes.md <<EOF
Current build [$LABEL](https://github.com/$GH_REPO/commit/$SOURCE_SHA) · [CI](https://github.com/$GH_REPO/actions/runs/$GITHUB_RUN_ID)

| Build metadata | Value |
| --- | --- |
| Version | \`$version\` |
| Built | \`$built_at\` |
| SHA-256 | \`$digest\` |

### Latest commit

EOF
gh api "repos/$GH_REPO/commits/$SOURCE_SHA" --jq .commit.message | sed 's/^/> /' >> notes.md
cat >> notes.md <<EOF

### Installation

From a managed installation, run \`coppertoys upgrade --channel $channel\`.
Return with \`coppertoys upgrade --channel stable\`. Restart agent sessions after switching.

This is a development build from [main](https://github.com/$GH_REPO/tree/main). Use a stable release for production work. The rolling tag and GitHub's source archives identify the current build's commit. The ZIP also contains the matching package source archives.
EOF
python3 -EsB ../tools/main_publish.py "$GH_REPO" "$file" notes.md "$SOURCE_SHA" --channel "$channel"
