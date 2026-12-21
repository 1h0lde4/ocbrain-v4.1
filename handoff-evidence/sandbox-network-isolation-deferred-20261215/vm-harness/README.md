# VM harness for the sandbox-network-isolation Docker-level evidence

Scratch tooling, not product code. It reproduces the disposable VM used for the B10 Docker-level evidence
(reconciliation document section 24.8). Everything needs root and a host with QEMU (`qemu-system-x86_64`),
`zstd`, `mkfs.ext4` and the Docker binaries (`dockerd`, `containerd`, `runc`, `docker`) installed. No KVM is required
(software emulation, about 9 s to boot). **Nothing here touches the host's network namespace or firewall:** the rules
are installed only inside the guest.

## Layout the scripts expect (WORK=/home/claude/work-scratch/vm)
- `$WORK/vmlinuz`: `/boot/vmlinuz-6.8.0-155-generic` from `apt-get download linux-image-6.8.0-155-generic` (`dpkg-deb -x`).
- `$WORK/extra/usr/lib/modules/6.8.0-155-generic/`: the modules from `linux-modules-6.8.0-155-generic` (still `.ko.zst`),
  moved under `usr/lib` because the host root is usr-merged (a real `/lib` directory in the overlay would hide the
  `/lib` symlink). `depmod` is not installed on the host: `apt-get download kmod`, `dpkg-deb -x kmod_*.deb extra`, then
  `bash -c 'exec -a depmod extra/usr/bin/kmod -b extra 6.8.0-155-generic'` before moving the modules.
- `$WORK/extra/guest/`: `run.sh`, `docker-up.sh`, `e9_rerun.py`, `e10_ipv6.py`, `stdimg.tar` (from `build-image-tar.sh`).
- `$WORK/ir/`: an initramfs tree with `bin/busybox` (a static busybox, for example `/usr/bin/busybox` of `busybox-static`),
  `m/{netfs,9pnet,9pnet_virtio,9p,overlay}.ko` (each `zstd -d` of the module of the same name) and `init` (= `initramfs-init.sh`).
  Pack it with `( cd ir && find . | busybox cpio -o -H newc | gzip -1 > ../initramfs.gz )` (there is no GNU cpio on the host).
- `$WORK/out/`: a writable 9p share. Put the job to run in `out/job.sh`; the guest's output lands in `out/console.log`.
- `run-vm.sh [seconds]` creates `docker.img` (8 GiB sparse ext4) on first use and boots the VM.

## How the guest is put together
The initramfs loads the 9p and overlay modules, mounts three virtio-9p shares (the host root, read-only; `extra`, read-only;
`out`, read-write), builds an overlay root (`lowerdir=extra:hostroot`, upper on tmpfs) and `switch_root`s into `run.sh`,
which mounts `/run`, cgroup v2 and devpts, brings `lo` up and runs `/out/job.sh`, then powers off. `docker-up.sh`
(sourced by a job) mounts the scratch disk on `/var/lib/docker`, enables the cgroup v2 controllers, starts `dockerd`
with the `cgroupfs` driver, waits for the server and `docker import`s `stdimg.tar` as `python:3.12-slim`.

## Known caveats
- The stand-in image is this host's Ubuntu userland, not the Debian `python:3.12-slim` image.
- The guest kernel is Ubuntu 6.8.0-155, not necessarily the hosted runner's kernel; Docker is the host's 29.10.1, not CI's pinned 29.8.2.
- The 9p export of `/` warns about multiple devices (file-id collisions are possible in principle; none were observed).
- Only the first-use paths of `run-vm.sh` and these notes were exercised; a rebuild from scratch was not rehearsed.

## B11 additions (2026-12-21)

`docker-up.sh` (honours `DOCKERD_EXTRA`), `job.sh` (copied to the shared output directory; reads the stage letter from `/out/chunk`), `run-chunks-list.sh a b c d n q p` (resumable driver on the host) and `stage_pool.py` (guest directory; stages `q` default pools, `p` a /22 pool). Results are in reconciliation section 25.5.
