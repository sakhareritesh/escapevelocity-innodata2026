#!/bin/bash
# Oracle solution: apply the EscapeVelocity reference implementation.
set -euo pipefail
cd /app
git apply --verbose --whitespace=nowarn /solution/patch.diff
