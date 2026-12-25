. /guest/docker-up.sh || exit 1
cd /home/claude/ocbrain-v4.1 || exit 1
export OCBRAIN_SANDBOX_DOCKER_IMAGE=python:3.12-slim PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/home/claude/ocbrain-v4.1:/home/claude/work-scratch/pysite
export OCBRAIN_TEST_CANARY_IMAGE=ocbrain-test/canary:local
L=/out/b12.log
{
echo 1 > /proc/sys/net/ipv6/conf/all/disable_ipv6; echo 1 > /proc/sys/net/ipv6/conf/default/disable_ipv6
docker ps -aq | xargs -r docker rm -f >/dev/null 2>&1
docker network ls -q --filter label=ocbrain.sandbox=1 | xargs -r docker network rm >/dev/null 2>&1
mkdir -p /tmp/c/bin && cp /usr/bin/busybox /tmp/c/bin/ && for a in sh nc timeout true; do ln -s busybox /tmp/c/bin/$a; done
tar -C /tmp/c -cf - . | docker import - ocbrain-test/canary:local >/dev/null && echo "canary image built from the host busybox: $(busybox | head -1)"
git -c safe.directory='*' log --oneline -1
P="env -u NO_PROXY -u no_proxy python3.12"
S=scripts/sandbox/provision_network_isolation.sh
sh $S remove
echo "--- rules absent"; $P /out/b12_checks.py rules-absent
sh $S install; sh $S verify
echo "--- provisioned"; $P /out/b12_checks.py provisioned
echo "--- canary image not provisioned"; $P /out/b12_checks.py no-image ocbrain-test/missing:none
echo "--- port held by another service"; $P /out/b12_checks.py collision
echo "--- controller without net_admin"; setpriv --bounding-set=-net_admin --inh-caps=-net_admin $P /out/b12_checks.py no-net-admin
echo "--- contract suite, pinned busybox replaced by the local canary"
$P -m pytest tests/core/sandbox/test_network_isolation_contract.py -p no:cacheprovider -W ignore -q 2>&1 | grep -E '^FAILED|passed|failed' | cut -c1-160
sh $S remove
echo "--- rules removed again"; $P /out/b12_checks.py rules-removed
echo "end: containers=$(docker ps -aq | wc -l) sandbox-networks=$(docker network ls -q --filter label=ocbrain.sandbox=1 | wc -l)"
} > $L 2>&1
