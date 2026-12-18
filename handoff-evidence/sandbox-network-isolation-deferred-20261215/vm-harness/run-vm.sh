#!/bin/sh
# usage: run-vm.sh [timeout_seconds]   (logs to out/console.log)
cd /home/claude/work-scratch/vm
T=${1:-600}
[ -f docker.img ] || { truncate -s 8G docker.img && mkfs.ext4 -q -F docker.img; }
timeout $T qemu-system-x86_64 -accel tcg,thread=multi -cpu max -smp 2 -m 3500 -machine q35 \
  -nodefaults -display none -serial stdio -no-reboot \
  -kernel vmlinuz -initrd initramfs.gz \
  -append "console=ttyS0 panic=1 loglevel=4 quiet" \
  -drive file=docker.img,format=raw,if=virtio,cache=unsafe \
  -virtfs local,path=/,mount_tag=hostroot,security_model=none,readonly=on,id=h0 \
  -virtfs local,path=/home/claude/work-scratch/vm/extra,mount_tag=extra,security_model=none,readonly=on,id=h1 \
  -virtfs local,path=/home/claude/work-scratch/vm/out,mount_tag=out,security_model=none,id=h2 \
  -nic none 2>&1 | tee out/console.log
