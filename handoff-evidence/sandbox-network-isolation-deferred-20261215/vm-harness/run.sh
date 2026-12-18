#!/bin/sh
# Guest PID 1 after switch_root. Everything it prints goes to the serial console.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root TERM=dumb
echo "guest: kernel $(uname -r), pid $$"
mount -t tmpfs -o size=256m tmpfs /run
mkdir -p /sys/fs/cgroup && mount -t cgroup2 none /sys/fs/cgroup
mkdir -p /dev/pts /dev/shm && mount -t devpts devpts /dev/pts && mount -t tmpfs tmpfs /dev/shm
ip link set lo up
echo "guest: job start"
if [ -f /out/job.sh ]; then /bin/sh /out/job.sh; echo "guest: job exit=$?"; else echo "guest: no /out/job.sh"; fi
echo "guest: poweroff"
sync
echo o > /proc/sysrq-trigger
sleep 30
