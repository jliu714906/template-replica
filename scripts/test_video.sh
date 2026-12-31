set -eu
script="$(realpath "$(dirname "$0")/video.py")"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cd "$temp"
ffmpeg -v error -f lavfi -i 'color=black:s=180x320:r=30:d=1[b];color=white:s=180x320:r=30:d=1.5[w];color=black:s=180x320:r=30:d=0.5[k];[b][w][k]concat=n=3:v=1:a=0' ref.mp4
python "$script" analyze ref.mp4 timeline.json
cat timeline.json
for i in 001 002 003; do
ffmpeg -v error -f lavfi -i "testsrc2=s=320x320:r=25:d=0.8,hue=h=$((i*90))" "$i.mp4"
done
ffmpeg -v error -f lavfi -i anullsrc=d=1 silent.wav
python "$script" render timeline.json result.mp4 --audio silent.wav
ffprobe -v error -show_streams -of json result.mp4 > info.json
python - <<'PY'
import json
assert [s['start'] for s in json.load(open('timeline.json'))['shots']]==[0,1,2.5]
v,a=json.load(open('info.json'))['streams']
assert (v['width'],v['height'],v['nb_frames'],a['codec_name'])==(180,320,'90','aac')
print('passed')
PY
mkdir clips
mv 00*.mp4 clips/
python "$(dirname "$script")/remake.py" ref.mp4 clips auto.mp4
test "$(ffprobe -v error -show_entries stream=nb_frames -of csv=p=0 auto.mp4)" = 90
studio="$(dirname "$script")/studio.py"
python "$studio" ref.mp4 library
test -s library/index.html
mkdir -p sets/short
cp clips/001.mp4 sets/short/
mv clips sets/full
python "$studio" library/template.json renders --batch sets --tone
python - <<'PY'
import json
assert json.load(open('renders/cut-full/report.json'))['规格通过']
assert sum('缺第' in w for w in json.load(open('renders/cut-short/report.json'))['提示'])==2
PY
