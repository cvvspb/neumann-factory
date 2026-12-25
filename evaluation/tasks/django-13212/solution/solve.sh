#!/bin/bash
set -euo pipefail
cd /testbed && git apply --verbose /solution/gold_patch.diff
