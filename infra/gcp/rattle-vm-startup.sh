#!/bin/bash
# Startup script of the Rattle build VM (docs/assumptions.md).
#
# Compute Engine runs this as root at every boot. The work is done once: the
# first boot installs the tools, checks out the pinned upstream commit, runs
# the compiler bootstrap, builds and runs one upstream sample with its proofs
# (Phase 0 item 2), and powers the VM off, whether or not the build succeeded.
# Later boots do nothing.
#
# The work runs in its own systemd unit, uar-bootstrap. A startup script is a
# child of the guest agent, and installing packages restarts that agent.
#
# Output goes to /var/log/uar-bootstrap.log and to the serial console:
#   gcloud compute instances get-serial-port-output rattle-build ...
# The outcome is in /var/lib/uar/status ("ok" or "failed: <step>").
set -u

RATTLE_SHA=3237c1496bb7566637d2bacf51c67d8c984d4e56
state=/var/lib/uar
log=/var/log/uar-bootstrap.log

if [ "${1:-}" != "--detached" ]; then
  mkdir -p "$state"
  if [ -e "$state/started" ]; then
    echo "uar: bootstrap was already started on $(cat "$state/started"); nothing to do"
    exit 0
  fi
  date -u +%FT%TZ > "$state/started"
  install -m 700 "$0" /usr/local/sbin/uar-bootstrap.sh
  systemd-run --unit=uar-bootstrap --description="UAR Rattle bootstrap" \
    /usr/local/sbin/uar-bootstrap.sh --detached
  exit 0
fi

exec > >(tee -a "$log" /dev/ttyS0) 2>&1

finish() {
  echo "$1" > "$state/status"
  echo "uar: status: $1"
  echo "uar: elapsed: ${SECONDS}s; powering off"
  sync
  shutdown -h now
  exit 0
}

echo "uar: environment"
echo "  kernel:  $(uname -r)"
echo "  cpu:     $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //')"
echo "  cpus:    $(nproc)"
echo "  avx2:    $(grep -qw avx2 /proc/cpuinfo && echo yes || echo no)"
echo "  memory:  $(awk '/MemTotal/ {printf "%.1f GiB", $2/1048576}' /proc/meminfo)"
echo "  image:   $(. /etc/os-release && echo "$PRETTY_NAME")"
echo "  commit:  $RATTLE_SHA"

echo "uar: installing packages"
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
apt-get update -q || finish "failed: apt-get update"
apt-get install -y -q build-essential git curl ca-certificates unzip zip python3 pkg-config ||
  finish "failed: apt-get install"

echo "uar: installing Bazelisk as bazel"
curl -fsSL -o /usr/local/bin/bazel \
  https://github.com/bazelbuild/bazelisk/releases/latest/download/bazelisk-linux-amd64 ||
  finish "failed: bazelisk download"
chmod 755 /usr/local/bin/bazel
echo "  sha256:  $(sha256sum /usr/local/bin/bazel | cut -d' ' -f1)"

id builder > /dev/null 2>&1 || useradd --create-home --shell /bin/bash builder

cat > /usr/local/bin/uar-build.sh <<BUILD
#!/bin/bash
set -euo pipefail
step() { echo "uar: step: \$1 (at \${SECONDS}s)"; echo "\$1" > /tmp/uar-step; }

step "rustup"
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain none
source "\$HOME/.cargo/env"

step "checkout"
mkdir -p "\$HOME/src/rattle"
cd "\$HOME/src/rattle"
git init -q
git remote add origin https://github.com/anthropics/rattle.git
git fetch -q --depth 1 origin $RATTLE_SHA
git checkout -q FETCH_HEAD
git rev-parse HEAD

step "toolchain"
cd "\$HOME/src/rattle/antt"
rustup toolchain install || true
rustup target add x86_64-unknown-linux-musl
rustc --version

step "bootstrap"
cd "\$HOME/src/rattle/rattle"
./bootstrap.sh

step "sample"
bazel --version
echo hello | bazel run //tests/programs/cat

step "done"
df -h / | tail -n 1
BUILD
chmod 755 /usr/local/bin/uar-build.sh

echo "uar: building as builder"
if sudo -u builder -H /usr/local/bin/uar-build.sh; then
  finish "ok"
else
  finish "failed: $(cat /tmp/uar-step 2> /dev/null || echo unknown)"
fi
