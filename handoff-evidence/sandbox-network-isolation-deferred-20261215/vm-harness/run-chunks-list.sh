#!/bin/sh
# usage: run-chunks-list.sh c1 c2 ...   resumable like run-chunks.sh; chunks: a b c d (pytest) p q (evidence stages)
cd /home/claude/work-scratch/vm
for c in "$@"; do
  if grep -q '^pytest exit=' out/b11-$c.log 2>/dev/null && grep -q '^end: ' out/b11-$c.log; then echo "chunk $c already done"; continue; fi
  rm -f out/b11-$c.log out/b11-$c.xml
  echo $c > out/chunk
  ./run-vm.sh 2700 > /dev/null 2>&1
  echo "chunk $c finished at $(date)"
done
