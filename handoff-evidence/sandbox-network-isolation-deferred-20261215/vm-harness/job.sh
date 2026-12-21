CHUNK=$(cat /out/chunk)
[ "$CHUNK" = p ] && DOCKERD_EXTRA="--default-address-pool base=10.99.0.0/22,size=24"
export DOCKERD_EXTRA
. /guest/docker-up.sh || exit 1
cd /home/claude/ocbrain-v4.1 || exit 1
export OCBRAIN_SANDBOX_DOCKER_IMAGE=python:3.12-slim PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=/home/claude/work-scratch/pysite
L=/out/b11-$CHUNK.log
{
echo "chunk=$CHUNK start: containers=$(docker ps -aq | wc -l) sandbox-networks=$(docker network ls -q --filter label=ocbrain.sandbox=1 | wc -l)"
docker ps -aq | xargs -r docker rm -f >/dev/null 2>&1
docker network ls -q --filter label=ocbrain.sandbox=1 | xargs -r docker network rm >/dev/null 2>&1
docker network ls -q --filter label=ocbrain.sandbox.probe | xargs -r docker network rm >/dev/null 2>&1
echo 1 > /proc/sys/net/ipv6/conf/all/disable_ipv6; echo 1 > /proc/sys/net/ipv6/conf/default/disable_ipv6
echo "ipv6: all=$(cat /proc/sys/net/ipv6/conf/all/disable_ipv6) default=$(cat /proc/sys/net/ipv6/conf/default/disable_ipv6) (set to 1 by the job; the stack itself is present)"
echo "retired network present: $(docker network ls --format '{{.Name}}' | grep -c '^ocbrain-sandbox-net$')"
} > $L 2>&1
case $CHUNK in
  a) K="b11_real or tc10_real or tc11_real or tc14_real" ;;
  b) K="tc13_real" ;;
  c) K="c2_ or tc16 or a6_runtime" ;;
  d) K="d10" ;;
  n) K="concurrent_creates_of_one or racing_for_the_last" ;;
  p|q) K="" ;;
esac
if [ "$CHUNK" = p ] || [ "$CHUNK" = q ]; then
  MODE=small-pool; [ "$CHUNK" = q ] && MODE=probe-default
  env -u NO_PROXY -u no_proxy python3.12 /guest/stage_pool.py $MODE >> $L 2>&1
  echo "pytest exit=$?" >> $L
  { echo "end: containers=$(docker ps -aq | wc -l) sandbox-networks=$(docker network ls -q --filter label=ocbrain.sandbox=1 | wc -l) probe-networks=$(docker network ls -q --filter label=ocbrain.sandbox.probe | wc -l)"; docker network ls --format '{{.Name}}'; } >> $L 2>&1
  exit 0
fi
env -u NO_PROXY -u no_proxy python3.12 -m pytest tests/core/sandbox/test_docker_backend.py -k "$K" -p no:cacheprovider -W ignore -v --durations=8 --junitxml=/out/b11-$CHUNK.xml >> $L 2>&1
echo "pytest exit=$?" >> $L
{ echo "end: containers=$(docker ps -aq | wc -l) sandbox-networks=$(docker network ls -q --filter label=ocbrain.sandbox=1 | wc -l) probe-networks=$(docker network ls -q --filter label=ocbrain.sandbox.probe | wc -l)"; docker network ls --format '{{.Name}}'; } >> $L 2>&1
