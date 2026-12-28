import bpy as b,os,sys
from pathlib import Path
backend,start,end=sys.argv[sys.argv.index('--')+1:]
p=b.context.preferences.addons['cycles'].preferences
p.compute_device_type=backend
p.refresh_devices()
for d in p.devices:
 d.use=d.type==backend
 if d.use:print('Rendering on',d.name,backend,flush=True)
if not any(d.use for d in p.devices):raise RuntimeError('No '+backend+' device available')
s=b.context.scene;s.cycles.device='GPU'
assert (s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage)==(3840,1600,100)
out=Path(b.path.abspath('//frames'));out.mkdir(exist_ok=True)
for i in range(int(start),int(end)+1):
 dest=out/f'{i:04}.png'
 if dest.exists() and dest.stat().st_size:continue
 s.frame_set(i);s.render.filepath=str(dest.with_suffix('.tmp.png'));s.render.use_overwrite=True
 b.ops.render.render(write_still=True);os.replace(s.render.filepath,dest)
