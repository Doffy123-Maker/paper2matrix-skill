"""Draw the pipeline figure. Run: python report/make_figures.py (needs matplotlib)."""
import json
from pathlib import Path
import matplotlib; matplotlib.use("pdf")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams.update({"pdf.fonttype":42,"font.family":"Arial"})
HERE=Path(__file__).resolve().parent; out=str(HERE)
T,O,P,G="#17657F","#B85A2E","#69408F","#44505A"
f=plt.figure(figsize=(5.5,1.0)); a=f.add_axes([0,0,1,1]); a.set_xlim(0,396); a.set_ylim(0,72); a.axis("off")
B=[("Query + paper","Task / data / metric"),("Page selection","Caption or overlap"),("Model + instruction","Bare / Format / skill"),("Validation","Value + line IDs")]
for i,(t,s) in enumerate(B):
    x=4+i*100
    a.add_patch(FancyBboxPatch((x+2,26),84,38,boxstyle="round,pad=2,rounding_size=4",fc="#EBF1F3",ec="none"))
    a.text(x+44,51,t,ha="center",va="center",color=T,weight="bold",size=7.6)
    a.text(x+44,37,s,ha="center",va="center",color=G,size=6.3)
    if i<3: a.annotate("",(x+99,45),(x+89,45),arrowprops=dict(arrowstyle="->",color=T,lw=1))
a.text(198,10,"Same page for every condition; one call per query; 120-token cap (600 when reasoning).",ha="center",va="center",color=G,size=6.8)
f.savefig(out+"/fig_pipeline.pdf"); plt.close(f)
