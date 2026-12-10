#!/bin/bash
# First-boot bootstrap. Full configuration is done by Ansible; this just makes the box reachable.
set -euxo pipefail
apt-get update -y
apt-get install -y python3 python3-apt
useradd -m -s /bin/bash -G sudo ops || true
mkdir -p /home/ops/.ssh
cp /home/ubuntu/.ssh/authorized_keys /home/ops/.ssh/authorized_keys
chown -R ops:ops /home/ops/.ssh && chmod 700 /home/ops/.ssh && chmod 600 /home/ops/.ssh/authorized_keys
echo "ops ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/90-ops && chmod 440 /etc/sudoers.d/90-ops
