#!/bin/bash
# Report script of the Rattle build VM (docs/assumptions.md).
#
# The serial console of a stopped VM cannot be read. To read the outcome of
# the bootstrap after the VM has powered itself off, boot it with this file
# as its startup script (infra/gcp/README.md). It prints the outcome and the
# end of the log to the serial console, waits ten minutes, and powers off.
# It changes nothing on the disk.
exec > /dev/ttyS0 2>&1
state=/var/lib/uar
log=/var/log/uar-bootstrap.log
echo "uar-report: status: $(cat "$state/status" 2> /dev/null || echo missing)"
echo "uar-report: started: $(cat "$state/started" 2> /dev/null || echo missing)"
grep -aE "uar: |^Stage [0-9]|^hello" "$log" | cut -c1-200 | tail -n 60 | sed 's/^/uar-report: /'
echo "uar-report: the end of the log"
tail -n 60 "$log" | cut -c1-300 | sed 's/^/uar-report: | /'
df -h / | tail -n 1 | sed 's/^/uar-report: disk: /'
echo "uar-report: end"
sleep 600
shutdown -h now
