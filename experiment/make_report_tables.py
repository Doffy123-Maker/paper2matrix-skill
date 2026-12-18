"""Build the two report tables and two figures from the stored results.

Usage: python make_report_tables.py   (writes results/report/tables.md and results/report/fig_*.{pdf,png})
Table 1: the iteration, 3B and 7B x 8 versions x training/test. Table 2: four models on the test set.
"""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
R=HERE/"results"
R3=R
OUT=R/"report"
VERSIONS=[("bare","Bare"),("bare_format","Format only"),("w1_format","Start (W1 + format)"),
          ("r1_format","Round 1: drop ± and marks"),("r2_format","Round 2: check row and column"),
          ("r3_format","Round 3: worked example"),("r4_format","Round 4: match Dev/Test"),
          ("r5_format","Round 5: line-ID rule (final)")]


def first(cond,*folders):
    for f in folders:
        p=f/f"{cond}.json"
        if p.exists():
            s=json.loads(p.read_text())["summary"]
            return {"n":s["n"],"valid":s["valid"],"strict":s["exact"]}
    return None


def iteration():
    sources={"3B train":[R3/"rerun_3b",R/"train_3b_rounds"],"3B test":[R/"test_3b",R/"test_3b_rest"],
             "7B train":[R/"rerun_7b"]+[R/f"iter_r{i}" for i in range(1,6)],"7B test":[R/"test_7b",R/"test_7b_rounds"]}
    return {col:{c:first(c,*fs) for c,_ in VERSIONS} for col,fs in sources.items()}


def claude(name):
    d=json.loads((HERE/"agent_loading"/"results"/name/"loading_analysis.json").read_text())["summary"]["answers_on_matched"]
    return {c:{"n":v["n"],"valid":v["strict_valid"],"strict":v["strict_exact"]} for c,v in d.items()}


def models(split="test"):
    rows={}
    for m in ("3b","7b"):
        if split=="test":
            t=[R/f"test_{m}",R/f"test_{m}_rest",R/f"test_{m}_rounds"]
        else:
            t=[R3/"rerun_3b",R/"train_3b_rounds"] if m=="3b" else [R/"rerun_7b",R/"iter_r5"]
        rows[m.upper()]={"Bare":first("bare",*t),"Format only":first("bare_format",*t),"Final skill":first("r5_format",*t),
                         "Format only + reasoning":first("bare_format",R/f"reason_{split}_{m}"),
                         "Final skill + reasoning":first("r5_format",R/f"reason_{split}_{m}")}
    names={"test":(("Haiku","bonus_test_haiku"),("Sonnet","bonus_test")),
           "train":(("Haiku","bonus_train_haiku"),("Sonnet","bonus_train_sonnet"))}[split]
    for label,name in names:
        if not (HERE/"agent_loading"/"results"/name/"loading_analysis.json").exists():
            continue
        c=claude(name)
        rows[label]={"Bare":c["bare"],"Format only":c["format_only"],"Final skill":c["final"],
                     "Format only + reasoning":None,"Final skill + reasoning":None}
    return rows


def cell(x): return "—" if x is None else f"{x['strict']}/{x['n']} ({x['valid']})"


def tables(it,mo):
    cols=list(it)
    t1=["| Version | "+" | ".join(cols)+" |","|---|"+"---|"*len(cols)]
    t1+=[f"| {label} | "+" | ".join(cell(it[c][k]) for c in cols)+" |" for k,label in VERSIONS]
    mc=list(next(iter(mo.values())))
    t2=["| Model | "+" | ".join(mc)+" |","|---|"+"---|"*len(mc)]
    t2+=[f"| {m} | "+" | ".join(cell(v[c]) for c in mc)+" |" for m,v in mo.items()]
    note="Cells: strictly correct / n (valid JSON). Strictly correct = valid JSON and the right number. Haiku and Sonnet reason on their own in Claude Code, so they have no reasoning column."
    return "## Table 1. Skill iteration\n\n"+"\n".join(t1)+"\n\n## Table 2. Models on the test set (22 queries)\n\n"+"\n".join(t2)+"\n\n"+note+"\n"


def figures(it,mo):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.edgecolor":"#999999","axes.labelcolor":"#191919",
                         "xtick.color":"#666666","ytick.color":"#666666"})
    BLUE,ORANGE,GRAY="#257de0","#f47230","#666666"
    # Figure 1: accuracy across versions
    fig,ax=plt.subplots(figsize=(6.6,3.0))
    xs=range(len(VERSIONS))
    for col,color,style in (("3B train",BLUE,"-"),("3B test",BLUE,"--"),("7B train",ORANGE,"-"),("7B test",ORANGE,"--")):
        ys=[100*v["strict"]/v["n"] if (v:=it[col][k]) else None for k,_ in VERSIONS]
        pts=[(x,y) for x,y in zip(xs,ys) if y is not None]
        ax.plot([p[0] for p in pts],[p[1] for p in pts],style,color=color,lw=2,marker="o",ms=4,label=col)
    claude_y={label:100*mo[label]["Final skill"]["strict"]/mo[label]["Final skill"]["n"] for label in ("Haiku","Sonnet")}
    for y in sorted(set(claude_y.values())):
        names=" and ".join(k for k,v in claude_y.items() if v==y)
        ax.axhline(y,color=GRAY,lw=1,ls=":"); ax.text(len(VERSIONS)-1,y+1.5,f"{names}, final skill (test)",va="bottom",ha="right",color=GRAY,fontsize=8)
    ax.set_xticks(list(xs)); ax.set_xticklabels(["Bare","Format\nonly","Start","R1","R2","R3","R4","R5\n(final)"])
    ax.set_ylabel("Strictly correct (%)"); ax.set_ylim(0,100); ax.grid(axis="y",color="#e5e5e5",lw=0.6); ax.set_axisbelow(True)
    for s in ("top","right"): ax.spines[s].set_visible(False)
    ax.legend(frameon=False,ncol=4,loc="center",bbox_to_anchor=(0.5,0.62),fontsize=8)
    fig.tight_layout(); fig.savefig(OUT/"fig_iteration.pdf"); fig.savefig(OUT/"fig_iteration.png",dpi=200); plt.close(fig)
    # Figure 2: what each answer was, per model and condition (test set)
    bars=[]
    for m,v in mo.items():
        for c,x in v.items():
            if x: bars.append((m,c,x))
    fig,ax=plt.subplots(figsize=(6.6,3.2))
    short={"Bare":"Bare","Format only":"Format","Final skill":"Final","Format only + reasoning":"Format\n+R","Final skill + reasoning":"Final\n+R"}
    pos=[];x=0;prev=None;ticks=[]
    for m,c,_ in bars:
        if prev and m!=prev: x+=0.7
        pos.append(x); ticks.append(short[c]); prev=m; x+=1
    segs=[("Correct and usable",BLUE,lambda d:d["strict"]),("Valid JSON, wrong number","#9cc3f0",lambda d:d["valid"]-d["strict"]),
          ("Not valid JSON","#d9d9d9",lambda d:d["n"]-d["valid"])]
    bottom=[0]*len(bars)
    for name,color,f in segs:
        h=[100*f(d)/d["n"] for _,_,d in bars]
        ax.bar(pos,h,bottom=bottom,color=color,width=0.8,edgecolor="white",linewidth=1,label=name)
        bottom=[b+y for b,y in zip(bottom,h)]
    ax.set_xticks(pos); ax.set_xticklabels(ticks,fontsize=7)
    groups={}
    for p,(m,_,_) in zip(pos,bars): groups.setdefault(m,[]).append(p)
    for m,ps in groups.items(): ax.text(sum(ps)/len(ps),104,m,ha="center",fontsize=9,color="#191919")
    ax.set_ylim(0,112); ax.set_ylabel("Share of 22 test queries (%)")
    for s in ("top","right"): ax.spines[s].set_visible(False)
    ax.legend(frameon=False,ncol=3,loc="upper center",bbox_to_anchor=(0.5,-0.2),fontsize=8)
    ax.text(1.0,-0.38,"+R = allowed to reason first",transform=ax.transAxes,ha="right",fontsize=7,color=GRAY)
    fig.tight_layout(); fig.savefig(OUT/"fig_models.pdf"); fig.savefig(OUT/"fig_models.png",dpi=200); plt.close(fig)


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    it,mo,mtr=iteration(),models("test"),models("train")
    text=tables(it,mo)+"\n## Table 2b. Models on the training set (30 queries)\n\n"+tables(it,mtr).split("## Table 2. Models on the test set (22 queries)\n\n")[1]
    (OUT/"tables.md").write_text(text); json.dump({"iteration":it,"models_test":mo,"models_train":mtr},open(OUT/"numbers.json","w"),indent=1)
    figures(it,mo); print((OUT/"tables.md").read_text())
