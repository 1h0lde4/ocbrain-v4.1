#!/bin/sh
# Builds stdimg.tar, the stand-in for python:3.12-slim (registries are blocked in the session workspace).
# Run on the host whose userland the VM shares. Output: ./stdimg.tar (imported in the guest by docker-up.sh).
set -e
PK=$(apt-cache depends --recurse --no-recommends --no-suggests --no-conflicts --no-breaks --no-replaces --no-enhances \
  python3.12-minimal libpython3.12-stdlib python3.12 coreutils dash bash grep sed util-linux procps findutils 2>/dev/null | grep '^\w' | sort -u)
INST=""; for p in $PK; do dpkg -s "$p" >/dev/null 2>&1 && INST="$INST $p"; done
for p in $INST; do dpkg -L "$p"; done | sort -u | grep -v '^/usr/share/\(doc\|man\|info\|locale\|lintian\|bash-completion\|zoneinfo\|perl\)' | grep -v '^/\.$' \
  | while read -r f; do [ -e "$f" ] || [ -L "$f" ] && echo "$f"; done | sed 's#^/##' | grep -v '^$' > imglist.rel
(cd / && tar --no-recursion -cf "$OLDPWD/stdimg.tar" -T "$OLDPWD/imglist.rel" 2>/dev/null)
mkdir -p imgx/etc imgx/tmp imgx/proc imgx/sys imgx/dev imgx/root imgx/var/tmp imgx/usr/bin
printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin\n' > imgx/etc/passwd
printf 'root:x:0:\nnogroup:x:65534:\n' > imgx/etc/group
cp -a /etc/ld.so.cache imgx/etc/; chmod 1777 imgx/tmp imgx/var/tmp; ln -sf python3.12 imgx/usr/bin/python3
tar -C imgx -rf stdimg.tar etc tmp proc sys dev root var usr/bin/python3
