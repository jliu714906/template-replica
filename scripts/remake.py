"""Create a matching cut from a reference and a folder of ordered clips."""
import argparse, json, re, subprocess, sys
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('reference',type=Path)
parser.add_argument('clips',type=Path)
parser.add_argument('output',type=Path)
parser.add_argument('--audio',type=Path)
a=parser.parse_args()
plan=a.output.with_suffix('.timeline.json')
if a.output.exists() or plan.exists():
    parser.error('成片或时间轴已存在，请换一个输出名')
clips=sorted((f for f in a.clips.iterdir() if f.is_file() and
              f.suffix.lower() in {'.mov','.mp4','.mkv','.webm','.m4v'} and
              f.resolve()!=a.reference.resolve()),
             key=lambda f:[int(x) if x.isdigit() else x for x in re.split(r'(\d+)',f.name.lower())])
tool=[sys.executable,str(Path(__file__).with_name('video.py'))]
subprocess.run(tool+['analyze',a.reference,plan],check=True)
p=json.loads(plan.read_text())
shots=p['shots']
import os
for i,shot in enumerate(shots):
    end=shots[i+1]['start'] if i+1<len(shots) else p['duration']
    shot['file']=os.path.relpath(clips[i],plan.parent) if i<len(clips) else ''
    print(f"{i+1}. {shot['start']:.2f}–{end:.2f} 秒  {shot['file'] or '缺少素材'}")
plan.write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf8')
if len(clips)<len(shots):
    sys.exit(f'还需 {len(shots)-len(clips)} 段素材。已保存 {plan}')
if len(clips)>len(shots):
    print(f'未使用末尾 {len(clips)-len(shots)} 段素材')
subprocess.run(tool+['render',plan,a.output]+(['--audio',a.audio] if a.audio else []),check=True)
