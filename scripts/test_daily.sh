set -eu
script="$(realpath "$(dirname "$0")/daily.py")"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cd "$temp"
mkdir clips
ffmpeg -v error -f lavfi -i testsrc2=s=180x320:d=1 -f lavfi -i anullsrc=d=1 clips/2.mp4
ffmpeg -v error -f lavfi -i testsrc2=s=320x180:d=1 clips/10.mp4
ffmpeg -v error -f lavfi -i anoisesrc=d=1:a=0.02 test.wav
printf '1\n00:00:00,100 --> 00:00:01,000\n日常分享\n' >test.srt
python "$script" clips out.mp4 --voice test.wav --srt test.srt --ambient .15
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,duration -of json out.mp4 > check.json
python - <<'PY'
import json
streams={s['codec_type']:s for s in json.load(open('check.json'))['streams']}
v,a=streams['video'],streams['audio']
assert v['width']==720 and v['height']==1280 and a['codec_name']=='aac'
assert all(abs(float(s['duration'])-2)<.08 for s in [v,a])
PY
