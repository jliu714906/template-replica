"""Cut a daily vlog from naturally ordered clips, with optional narration and SRT."""
import argparse, json, re, subprocess, tempfile, shutil
from pathlib import Path

def info(f):
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',f]))
    streams={s['codec_type']:s for s in data['streams']}
    return float(data['format']['duration']),streams

def encode(*args):
    subprocess.run(['ffmpeg','-v','error','-n','-filter_complex_threads','2',*args],check=True)

p=argparse.ArgumentParser()
p.add_argument('folder',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--voice',type=Path)
p.add_argument('--seconds',type=float,default=3)
p.add_argument('--ambient',type=float,default=0)
p.add_argument('--landscape',action='store_true')
p.add_argument('--srt',type=Path)
a=p.parse_args()
if a.seconds<=0 or not 0<=a.ambient<=1 or a.output.exists():
    p.error('检查时长、原声音量 0–1 或输出文件是否已存在')
files=sorted([f.resolve() for f in a.folder.iterdir() if f.suffix.lower() in {'.mp4','.mov','.mkv','.m4v','.webm'}],
             key=lambda f:[int(x) if x.isdigit() else x for x in re.split(r'(\d+)',f.name.lower())])
if not files:
    p.error('没有视频素材')
w,h=(1280,720) if a.landscape else (720,1280)
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    paths=[]
    total=0
    for i,f in enumerate(files):
        length,streams=info(f)
        d=min(float(streams['video'].get('duration',length)),a.seconds)
        start=max(0,(float(streams['video'].get('duration',length))-d)/2)
        clip=folder/f'{i}.mp4'
        paths.append("file '"+clip.as_posix()+"'")
        sound='audio' in streams and a.ambient>0
        inputs=[] if sound else ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
        encode('-ss',str(start),'-i',f,*inputs,'-map','0:v:0','-map','0:a:0' if sound else '1:a:0',
               '-vf',f'fps=30,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,format=yuv420p',
               '-af',f'volume={a.ambient},apad','-ar','48000','-ac','2','-t',str(d),
               '-c:v','libx264','-preset','veryfast','-c:a','aac',clip)
        print(f'{total:.2f}–{total+d:.2f}s {f.name} 入点 {start:.2f}s')
        total+=d
    if a.voice and info(a.voice)[0]>total+.03:
        p.error(f'配音超过画面总长 {total:.2f} 秒，请增加镜头时长或精简旁白')
    listing=folder/'clips.txt'
    listing.write_text('\n'.join(paths))
    mix=['-map','0:a:0']
    if a.voice:
        mix=['-i',a.voice,'-filter_complex',
             '[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad[vo];[0:a][vo]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:latency=1[a]',
             '-map','[a]']
    picture=['-c:v','copy']
    if a.srt:
        shutil.copyfile(a.srt,folder/'voice.srt')
        picture=['-vf',f"subtitles={folder}/voice.srt:force_style='FontName=Noto Sans CJK SC,FontSize=14,Outline=1,MarginV=28'",'-c:v','libx264']
    encode('-f','concat','-safe','0','-i',listing,*mix,'-map','0:v:0',*picture,
           '-t',str(total),'-c:a','aac','-ar','48000','-movflags','+faststart',a.output)
