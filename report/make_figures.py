"""Draw the two report figures. Run: python report/make_figures.py (needs matplotlib)."""
import json
from pathlib import Path
import matplotlib; matplotlib.use("pdf")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams.update({"pdf.fonttype":42,"font.family":"Arial"})
HERE=Path(__file__).resolve().parent; out=str(HERE)
T,O,P,G="#17657F","#B85A2E","#69408F","#44505A"
f=plt.figure(figsize=(5.5,1.0)); a=f.add_axes([0,0,1,1]); a.set_xlim(0,396); a.set_ylim(0,72); a.axis("off")
B=[("Query + paper","Task / data / metric"),("Page selection","Caption or overlap"),("Model + condition","Bare / Skill v1 / Skill v2"),("Validation","Value + line IDs")]
for i,(t,s) in enumerate(B):
    x=4+i*100
    a.add_patch(FancyBboxPatch((x+2,26),84,38,boxstyle="round,pad=2,rounding_size=4",fc="#EBF1F3",ec="none"))
    a.text(x+44,51,t,ha="center",va="center",color=T,weight="bold",size=7.6)
    a.text(x+44,37,s,ha="center",va="center",color=G,size=6.3)
    if i<3: a.annotate("",(x+99,45),(x+89,45),arrowprops=dict(arrowstyle="->",color=T,lw=1))
a.text(198,10,"Shared inputs and checkpoint; one call per query; 120 generated-token cap.",ha="center",va="center",color=G,size=6.8)
f.savefig(out+"/fig_pipeline.pdf"); plt.close(f)
C=json.loads((HERE.parent/"experiment/results/heldout_analysis.json").read_text())["conditions"]
R={n:(C[c]["valid"],C[c]["exact"],C[c]["diagnostic_numeric_exact"]) for n,c in (("Bare","bare"),("Skill v1","v1"),("Skill v2","v2"))}
f=plt.figure(figsize=(5.5,1.6)); a=f.add_axes([0.07,0.13,0.91,0.70])
for j,(n,c) in enumerate([("Valid output",T),("Strict exact",O),("Relaxed numeric",P)]):
    v=[r[j] for r in R.values()]; xs=[i+(j-1)*.2 for i in range(3)]
    a.bar(xs,v,.17,color=c,label=n,zorder=3)
    for x,y in zip(xs,v): a.text(x,y+.7,str(y),ha="center",size=7.5,color=c,weight="bold")
a.set_xticks(range(3),R,size=8); a.set_yticks([0,10,20,30]); a.tick_params(axis="y",labelsize=7,length=0,colors=G); a.tick_params(axis="x",length=0)
a.set_ylim(0,30); a.grid(axis="y",color="#D5DDE0",lw=.6,zorder=0)
for k in a.spines: a.spines[k].set_visible(False)
f.legend(loc="upper center",ncol=3,frameon=False,fontsize=7.5,handlelength=1,handleheight=1,columnspacing=4)
f.savefig(out+"/fig_results.pdf")
