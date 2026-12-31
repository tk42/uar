#!/bin/bash
# Startup script of the Rattle build VM for a work session (docs/phase0.md).
#
# Compute Engine runs this as root at every boot. It changes nothing on the
# disk. It only makes sure that a VM that is left running does not stay up:
# the VM powers itself off four hours after it has booted. A session that
# needs longer stops and starts the VM again.
set -u

shutdown -h +240 "uar: the session limit of four hours"
echo "uar-session: booted $(date -u +%FT%TZ); power-off is scheduled in 240 minutes" > /dev/ttyS0
