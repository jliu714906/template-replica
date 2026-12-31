"""Analyze hard cuts and conform replacement clips to a JSON timeline."""
import argparse, json, re, subprocess
from fractions import Fraction
from pathlib import Path

def run(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, text=True).stdout

def analyze(a):
    info=json.loads(run('ffprobe','-v','error','-select_streams','v:0','-show_streams','-show_format','-of','json',a.reference))
    v=info['streams'][0]
    duration=float(v.get('duration') or info['format']['duration'])
    fps=Fraction(v['avg_frame_rate'])
    if not 1 <= fps <= 120:
        fps=Fraction(30)
    w,h=v['width'],v['height']
    if any(int(x.get('rotation',0))%180 for x in v.get('side_data_list',[])):
        w,h=h,w
    log=subprocess.run(['ffmpeg','-hide_banner','-i',a.reference,'-an','-vf',
        f"setpts=PTS-STARTPTS,scale=320:-2,select='gt(scene,{a.threshold})',showinfo",
        '-f','null','-'],stderr=subprocess.PIPE,text=True,check=True).stderr
    cuts=[0]
    for t in re.findall(r'pts_time:([0-9.e+-]+)',log):
        t=float(t)
        if min(t-cuts[-1],duration-t)>=a.minimum:
            cuts.append(t)
    cuts.append(duration)
    plan=dict(width=w//2*2,height=h//2*2,fps=str(fps),
        shots=[dict(start=round(t,6),file=f'{i+1:03}.mp4',offset=0) for i,t in enumerate(cuts[:-1])],
        duration=duration)
    with open(a.plan,'x',encoding='utf8') as f:
        json.dump(plan,f,indent=2,ensure_ascii=False)

def render(a):
    p=json.loads(a.plan.read_text(encoding='utf8'))
    w,h=int(p['width']),int(p['height'])
    fps=Fraction(str(p['fps']))
    shots=p['shots']
    frames=[round(float(s['start'])*fps) for s in shots]+[round(float(p['duration'])*fps)]
    if not shots or frames[0]!=0 or fps<=0 or min(w,h)<=0 or w%2 or h%2:
        raise ValueError('请检查首镜起点、帧率及偶数宽高')
    cmd=['ffmpeg','-v','error','-n','-filter_complex_threads','2']
    filters=[]
    for i,s in enumerate(shots):
        n=frames[i+1]-frames[i]
        if n<=0:
            raise ValueError('镜头必须递增且至少一帧')
        clip=(a.plan.parent/s['file']).resolve(strict=True)
        cmd+=['-stream_loop','-1','-ss',str(float(s.get('offset',0))),'-i',str(clip)]
        tone = "eq=brightness="+str(float(s["brightness"]))+"," if "brightness" in s else ""
        filters.append(f'[{i}:v]setpts=PTS-STARTPTS,fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,{tone}format=yuv420p,trim=end_frame={n},setpts=PTS-STARTPTS[v{i}]')
    filters.append(''.join(f'[v{i}]' for i in range(len(shots)))+f'concat=n={len(shots)}:v=1:a=0[out]')
    if a.audio:
        cmd+=['-i',str(a.audio)]
    cmd+=['-filter_complex',';'.join(filters),'-map','[out]']
    if a.audio:
        cmd+=['-map',f'{len(shots)}:a:0','-af','apad','-shortest','-c:a','aac']
    run(*cmd,'-r',str(fps),'-c:v','libx264','-crf','18','-movflags','+faststart',a.output)

parser=argparse.ArgumentParser()
subs=parser.add_subparsers(required=True)
x=subs.add_parser('analyze')
x.add_argument('reference')
x.add_argument('plan',type=Path)
x.add_argument('--threshold',type=float,default=.30)
x.add_argument('--minimum',type=float,default=.15)
x.set_defaults(func=analyze)
x=subs.add_parser('render')
x.add_argument('plan',type=Path)
x.add_argument('output')
x.add_argument('--audio',type=Path)
x.set_defaults(func=render)
args=parser.parse_args()
args.func(args)
