"""Deterministic procedural foley (stdlib only). Original work, released CC0; rerun reproduces identical bytes."""
import math,random,struct,wave,sys
from pathlib import Path
SR=44100
def write(path,samples):
    peak=max(1e-9,max(abs(s) for s in samples));g=min(1,.89/peak)
    with wave.open(str(path),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR)
        w.writeframes(b''.join(struct.pack('<h',int(max(-1,min(1,s*g))*32767)) for s in samples))
def env(n,a=.004,d=6.0):return [min(1,i/(a*SR))*math.exp(-d*i/n*(n/SR)) for i in range(n)]
def tone(f0,f1,dur,decay,gain=1):
    n=int(dur*SR);e=env(n,.003,decay);ph=0;o=[]
    for i in range(n):
        f=f0+(f1-f0)*i/n;ph+=2*math.pi*f/SR;o.append(math.sin(ph)*e[i]*gain)
    return o
def noise(dur,decay,seed,lp0=.5,lp1=.5,gain=1):
    r=random.Random(seed);n=int(dur*SR);e=env(n,.003,decay);y=0;o=[]
    for i in range(n):
        a=lp0+(lp1-lp0)*i/n;y+=(r.uniform(-1,1)-y)*a;o.append(y*e[i]*gain)
    return o
def mixl(*parts):
    n=max(len(p) for p in parts);return [sum(p[i] if i<len(p) else 0 for p in parts) for i in range(n)]
def delay(p,sec):return [0]*int(sec*SR)+p
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'assets/sfx'
out.mkdir(parents=True,exist_ok=True)
write(out/'comedic_impact.wav',mixl(tone(110,42,.45,7,1.0),noise(.06,40,1,.9,.9,.7),delay(tone(420,170,.4,5,.35),.08)))
write(out/'phone_ping.wav',mixl(tone(880,880,.5,7,.7),delay(tone(1320,1320,.45,8,.55),.11)))
write(out/'whoosh.wav',noise(.5,5,2,.04,.5,1)[:int(.25*SR)]+noise(.5,5,3,.5,.04,1)[int(.25*SR):])
write(out/'dumbbell_clank.wav',mixl(*[tone(f,f*.995,.55,9,g) for f,g in((1180,.7),(1760,.5),(2480,.35),(3320,.2))],noise(.02,60,4,.9,.9,.6)))
write(out/'footstep_soft.wav',mixl(tone(95,60,.12,25,.9),noise(.08,40,5,.18,.18,.5)))
write(out/'ui_pop.wav',tone(500,950,.12,22,1))
write(out/'cup_clink.wav',mixl(tone(2400,2390,.28,14,.6),tone(3180,3170,.22,16,.4)))
write(out/'sigh_air.wav',noise(.9,3,6,.05,.22,.8))
