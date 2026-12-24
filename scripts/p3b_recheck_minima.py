"""P3b check, after the run: refit every noise-free case from 30 starts (was 10). Needs the per-case scratch records."""
import json,torch,numpy as np
import multiprocessing as mp
from scripts import p3b_window as w
from descatter import physics as ph
def f(j):
    arm,a=j; torch.set_num_threads(1); rng=np.random.default_rng(77)
    s=ph.sigma_for_radius(a); th=torch.tensor([[.1,a,1.5,.2,1,0,0]],dtype=w.D); y=w.model(th,w.NU_AB,w.ARMS['correct']); n=len(w.NU_A); o=[arm,a]
    p0=w.starts(a,rng,30); p0[1:,1]=torch.tensor(np.linspace(.4,1.9,29))*a; p0[1:,4]=(a/p0[1:,1]).clamp(.3,3)
    for nu,d in ((w.NU_A,y[:,:n]),(w.NU_AB,y)):
        p,c=w.fit(d.expand(30,-1),nu,w.ARMS[arm],s,p0,iters=40); i=c.argmin(); o+=[float(p[i,1]/a-1),float(c[i])]
    return o
if __name__=='__main__':
    r={(q['arm'],q['a_um']):q for q in json.load(open('results/p3b/main/report.json'))['cases'] if not q['high_bands']}
    raw={ (d['arm'],d['a_um']):d for d in (json.load(open(f'/home/user/p3_runs/p3b/{i:02d}.json')) for i in range(36))}
    with mp.get_context('spawn').Pool(4) as P:
        for arm,a,b,d,b2,d2 in P.imap_unordered(f,[(m,x) for m in w.ARMS if m not in ('correct','g0') for x in w.RADII]):
            o=raw[arm,a]
            if d<o['noise_free_delta_A']-.01 or d2<o['noise_free_delta_AB']-.01: print('LOWER',arm,a,'A %.3f/%.1f -> %.3f/%.1f'%(o['noise_free_b_A'],o['noise_free_delta_A'],b,d),'AB %.3f/%.1f -> %.3f/%.1f'%(o['noise_free_b_AB'],o['noise_free_delta_AB'],b2,d2),flush=True)
            else: print('ok',arm,a,flush=True)
            if d>o['noise_free_delta_A']+.5: print('note: 30-start worse',arm,a)
    print('checked')
