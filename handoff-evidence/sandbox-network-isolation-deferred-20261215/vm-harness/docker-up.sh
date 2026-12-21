# sourced by job scripts: bring up dockerd on the scratch disk and import the stand-in image
mkdir -p /var/lib/docker /etc/docker /run/docker
mount -t ext4 /dev/vda /var/lib/docker || echo "mount docker disk FAILED"
echo +cpu +memory +pids +io > /sys/fs/cgroup/cgroup.subtree_control 2>/dev/null
echo "cgroup controllers: $(cat /sys/fs/cgroup/cgroup.controllers) | subtree: $(cat /sys/fs/cgroup/cgroup.subtree_control)"
modprobe overlay; modprobe br_netfilter; modprobe veth; modprobe bridge
(dockerd --host=unix:///run/docker.sock --exec-opt native.cgroupdriver=cgroupfs --log-level=warn ${DOCKERD_EXTRA} > /out/dockerd.log 2>&1 &)
i=0; while ! docker version --format "{{.Server.Version}}" >/dev/null 2>&1; do i=$((i+1)); [ $i -gt 120 ] && { echo "dockerd did not come up"; tail -20 /out/dockerd.log; exit 1; }; sleep 1; done
echo "dockerd up after ${i}s"
IMGTAG=${IMGTAG:-python:3.12-slim}
# re-import when the stand-in lacks `hostname` (the first tar did); the tag is replaced, containers none
docker run --rm --network none $IMGTAG hostname >/dev/null 2>&1 || { docker rmi -f $IMGTAG >/dev/null 2>&1; docker import /guest/stdimg.tar $IMGTAG; }
