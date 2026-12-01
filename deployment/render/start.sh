#!/usr/bin/env bash

set -euo pipefail

# Require authentication for cloud deployment.
export RACKINSIGHT_REQUIRE_AUTH=1

# Start RackInsight AI.
exec gunicorn \
    -c gunicorn.conf.py \
    --bind "0.0.0.0:${PORT:-10000}" \
    app:app
