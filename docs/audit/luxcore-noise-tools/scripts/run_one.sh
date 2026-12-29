#!/bin/bash
# run_one.sh CASE SEED VARIANT [FACTOR]  -> renders a copy of the package into $T/renders/<case>-<variant>-s<seed>
T="/mnt/c/Users/<user>/AppData/Local/Sunroom/compare/plan5-trial-20261125-212843"
CASE=$1; SEED=$2; VAR=$3; FACTOR=${4:-1}
SRC="/mnt/c/Users/<user>/AppData/Local/Sunroom/compare/20261125-024031/$CASE/gpu"
NAME=$CASE-$VAR-s$SEED
D=$T/renders/$NAME; mkdir -p $D
cp $SRC/scene.glb $SRC/scene.sh3d_render.json $D/
PYEXE="/mnt/c/Users/<user>/AppData/Local/Sunroom/renderer/python/python.exe"
cd /mnt/c
start=$(date +%s)
"$PYEXE" -X utf8 "$(wslpath -w $T/scripts/trial_worker.py)" "$(wslpath -w $D/scene.sh3d_render.json)" $SEED $VAR $FACTOR > $D/done.json 2> $D/worker-stderr.log
rc=$?
el=$(( $(date +%s)-start ))
rm -f $D/scene.glb $D/final.exr $D/preview.png
info=$(python3 -c "import json;d=json.load(open('$D/done.json'));print(d['type'],d.get('device'),d.get('samples'),d.get('times',{}).get('render_s'),d.get('message',''))" 2>&1)
echo "$NAME rc=$rc wall=${el}s $info" | tee -a $T/renders/runs.log
echo $el >> $T/renders/wall_seconds.txt
