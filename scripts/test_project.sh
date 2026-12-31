set -eu
script="$(realpath "$(dirname "$0")/project.py")"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cd "$temp"
mkdir media
ffmpeg -v error -f lavfi -i testsrc2=s=320x180:d=1 -f lavfi -i anoisesrc=d=1:a=0.02 media/1.mp4
ffmpeg -v error -f lavfi -i testsrc=s=180x320 -frames:v 1 media/2.png
cp media/2.png media/3.png
ffmpeg -v error -f lavfi -i anoisesrc=d=4.1:a=0.02 test.wav
printf '1\n00:00:00,100 --> 00:00:01,000\n日常分享\n' >test.srt
python "$script" init media project.json --smart
python "$script" render project.json v1
python - <<'PY'
import json
p=json.load(open('project.json'))
assert len(p['shots'])==2
p.update(voice_file='test.wav',srt='test.srt')
p['style']['ambient']=.15
json.dump(p,open('edit.json','w'))
PY
python "$script" render edit.json v2
cat v2/report.json
python - <<'PY'
import json
r=json.load(open('v2/report.json'))
assert r['timing_ok'] and r['reused']==2
PY
python "$script" init media copy.json --style v2/style.json --platform B站
