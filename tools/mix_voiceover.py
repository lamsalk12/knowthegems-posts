import json,subprocess,sys,wave,numpy as np
spec=json.load(open(sys.argv[1])); vid=sys.argv[2]; out=sys.argv[3]; tts=sys.argv[4]
durs=[spec['open_dur']]+[x['dur'] for x in spec['facts']]+[spec['outro_dur']]
SR=44100
def load(p):
    subprocess.run(['ffmpeg','-y','-loglevel','error','-i',p,'-ac','1','-ar',str(SR),'/tmp/_m.wav'],check=True)
    w=wave.open('/tmp/_m.wav'); return np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
music=load(vid); T=len(music)
voice=np.zeros(T,np.float32); mask=np.zeros(T,np.float32)
t0=0
for i,d in enumerate(durs):
    v=load(f'{tts}/n{i:02d}.wav'); s=int((t0+0.4)*SR); e=min(T,s+len(v))
    voice[s:e]+=v[:e-s]; mask[max(0,s-int(.3*SR)):min(T,e+int(.4*SR))]=1; t0+=d
k=int(.25*SR); mask=np.convolve(mask,np.ones(k)/k,'same')
gain=0.55-0.38*mask
mix=music*gain+voice*1.0
mix=mix/max(1,np.abs(mix).max()/0.95)
with wave.open('/tmp/_mix.wav','wb') as w:
    w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR);w.writeframes((mix*32767).astype(np.int16).tobytes())
subprocess.run(['ffmpeg','-y','-loglevel','error','-i',vid,'-i','/tmp/_mix.wav','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',out],check=True)
print('ok',T/SR)
