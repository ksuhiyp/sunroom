#!/bin/bash
# Runs the trial matrix one render at a time; stops when the summed worker wall time passes the budget.
T="/mnt/c/Users/<user>/AppData/Local/Sunroom/compare/plan5-trial-20261125-212843"
BUDGET=${BUDGET:-1500}
cd $T/scripts
over() { local s; s=$(awk '{t+=$1} END{print t+0}' $T/renders/wall_seconds.txt); [ "$s" -gt "$BUDGET" ]; }
skipC=0
run() {  # case seed variant [factor]
  local name=$1-$3-s$2
  [ -f $T/renders/$name/final.npz ] && { echo "skip $name (done)"; return; }
  if over; then echo "BUDGET passed: stopping before $name" | tee -a $T/renders/runs.log; exit 0; fi
  if [ "$3" = C ] && [ $skipC = 1 ]; then echo "skip $name (C rejected)" | tee -a $T/renders/runs.log; return; fi
  ./run_one.sh "$@"
  if [ "$3" = C ] && [ ! -f $T/renders/$name/final.npz ]; then skipC=1; echo "C failed: see $name/done.json" | tee -a $T/renders/runs.log; fi
}
CASES="example7-night modern-flat example7 modern-flat-night"
for c in $CASES; do run $c 11 A; done
for c in $CASES; do run $c 12 A; done
for c in $CASES; do run $c 11 B; done
for c in $CASES; do run $c 11 C; done
run example7-night 21 R 8
run modern-flat 21 R 8
for c in $CASES; do run $c 12 B; done
for c in $CASES; do run $c 12 C; done
echo MATRIX-FINISHED | tee -a $T/renders/runs.log
