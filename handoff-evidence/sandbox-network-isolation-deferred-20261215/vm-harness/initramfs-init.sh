#!/bin/busybox sh
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t devtmpfs dev /dev
echo "initramfs: loading 9p and overlay"
for m in netfs 9pnet 9pnet_virtio 9p overlay; do insmod /m/$m.ko || echo "insmod $m FAILED"; done
O="trans=virtio,version=9p2000.L,msize=524288"
mount -t 9p -o $O,ro hostroot /lower || echo "mount hostroot FAILED"
mount -t 9p -o $O,ro extra /extra || echo "mount extra FAILED"
mount -t 9p -o $O out /out || echo "mount out FAILED"
mount -t tmpfs -o size=1536m tmpfs /upper
mkdir -p /upper/u /upper/w
mount -t overlay overlay -o lowerdir=/extra:/lower,upperdir=/upper/u,workdir=/upper/w /newroot || echo "mount overlay FAILED"
mkdir -p /newroot/out /newroot/proc /newroot/sys /newroot/dev
mount --move /proc /newroot/proc
mount --move /sys /newroot/sys
mount --move /dev /newroot/dev
mount --move /out /newroot/out
echo "initramfs: switching root"
exec switch_root /newroot /bin/sh /guest/run.sh
