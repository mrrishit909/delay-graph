"""Step 6: charts.   ./venv/bin/python charts.py -> charts/01_model.png (Graphviz), 02_turn.png, 03_chains.png, 04_hours.png, 05_airports.png"""
import json
import shutil
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).parent
R = HERE / "results"
INK, DIM, GRID, BG, BLUE, ORANGE, GRAY = "#f2f2f0", "#8a8a87", "#1d1d1d", "#0b0b0b", "#3987e5", "#d95926", "#9a9a96"
plt.rcParams.update({"figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG, "text.color": INK,
                     "axes.edgecolor": "#3a3a3a", "axes.labelcolor": DIM, "xtick.color": DIM, "ytick.color": DIM,
                     "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 1,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 11, "axes.titlesize": 13,
                     "axes.titlelocation": "left", "axes.titlepad": 12})
DOT = shutil.which("dot") or str(Path.home() / "micromamba" / "envs" / "analyst" / "bin" / "dot")


def save(fig, name):
    fig.tight_layout(); fig.savefig(HERE / "charts" / name, dpi=150); plt.close(fig)


def model():
    f = lambda name, label, fill: f'  {name} [label="{label}", fillcolor="{fill}"];'
    lines = ['digraph M {', '  graph [bgcolor="#0b0b0b", rankdir=LR, nodesep=0.35, ranksep=0.7, fontname="Helvetica", fontcolor="#8a8a87", fontsize=11, labelloc=t, label="The graph model, with illustrative numbers (not a real flight)"];',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, fontcolor="#f2f2f0", color="#3a3a3a"];',
             '  edge [color="#8a8a87", fontname="Helvetica", fontsize=10, fontcolor="#c8c8c4"];',
             f("dfw", "Airport DFW", "#2a2a2a"), f("ord", "Airport ORD", "#2a2a2a"), f("lga", "Airport LGA", "#2a2a2a"),
             f("f1", "Flight 1\\nleft 75 min late\\n(root)", "#4a2414"), f("f2", "Flight 2\\nleft 52 min late", "#5a3a20"),
             f("f3", "Flight 3\\nleft 20 min late", "#5a3a20"), f("f4", "Flight 4\\non time", "#1f3b5c"),
             '  f1 -> f2 [label="NEXT\\nturn 45 min"]; f2 -> f3 [label="NEXT\\nturn 50 min"]; f3 -> f4 [label="NEXT\\nturn 95 min"];',
             '  f1 -> dfw [label="FROM", style=dashed]; f1 -> ord [label="TO", style=dashed]; f2 -> ord [label="FROM", style=dashed];',
             '  f2 -> lga [label="TO", style=dashed];', '  {rank=same; f1; f2; f3; f4}', "}"]
    (HERE / "charts" / "model.dot").write_text("\n".join(lines) + "\n")
    subprocess.run([DOT, "-Tpng", "-Gdpi=130", str(HERE / "charts" / "model.dot"), "-o", str(HERE / "charts" / "01_model.png")], check=True)


def main():
    (HERE / "charts").mkdir(exist_ok=True)
    model()
    t = pd.read_csv(R / "turn_buffer.csv")
    labels = [x.split(": ")[1] for x in t["scheduled_turn_min"]]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.bar(labels, t["pct_next_leaves_late"], color=[ORANGE if v > 80 else BLUE for v in t["pct_next_leaves_late"]], width=0.6)
    for i, (v, n) in enumerate(zip(t["pct_next_leaves_late"], t["late_arrivals"])):
        ax.text(i, v + 1.5, f"{v:g}%", ha="center", color=INK, fontsize=10)
        ax.text(i, 4, f"{n:,}", ha="center", color=BG, fontsize=8.5)
    ax.set_ylim(0, 105); ax.set_xlabel("scheduled turnaround before the next flight (minutes)")
    ax.set_ylabel("next flight leaves 15+ min late (%)"); ax.grid(axis="x", visible=False)
    ax.set_title("When a plane lands late, a short turnaround passes the delay on almost every time")
    save(fig, "02_turn.png")

    c = pd.read_csv(R / "chain_lengths.csv")
    s = json.loads((R / "chains_summary.json").read_text())
    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.bar(c["downstream_flights"].astype(str), c["roots"], color=[GRAY] + [BLUE] * (len(c) - 1), width=0.6)
    for i, (n, p) in enumerate(zip(c["roots"], c["pct"])):
        ax.text(i, n + 200, f"{n:,} ({p:g}%)", ha="center", color=INK, fontsize=9.5)
    ax.set_xlabel("later flights of the same aircraft that also left late"); ax.set_ylabel("root delays")
    ax.grid(axis="x", visible=False); ax.set_ylim(0, c["roots"].max() * 1.15)
    ax.set_title(f"{s['roots']:,} delays that started with that flight, June 2026: {100 * s['roots_that_spread'] / s['roots']:.0f}% spread down the line")
    save(fig, "03_chains.png")

    h = pd.read_csv(R / "root_hours.csv")
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.bar(h["period"], h["mean_downstream_flights"], color=BLUE, width=0.55)
    for i, v in enumerate(h["mean_downstream_flights"]):
        ax.text(i, v + 0.03, f"{v:.2f}", ha="center", color=INK, fontsize=10)
    ax.set_ylabel("later late flights per root"); ax.set_xlabel("scheduled departure of the root delay")
    ax.grid(axis="x", visible=False); ax.set_ylim(0, 1.6)
    ax.set_title("A morning delay has the whole day to spread")
    save(fig, "04_hours.png")

    a = pd.read_csv(R / "root_airports.csv").iloc[::-1]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.barh(a["origin"], a["downstream_flights"], color=BLUE, height=0.6)
    for i, (n, r) in enumerate(zip(a["downstream_flights"], a["roots"])):
        ax.text(n + 15, i, f"{n:,} later flights from {r:,} roots", va="center", color=INK, fontsize=9)
    ax.set_xlim(0, a["downstream_flights"].max() * 1.45); ax.grid(axis="y", visible=False)
    ax.set_xlabel("later flights delayed by delays that started at this airport")
    ax.set_title("Where the spreading delays started")
    save(fig, "05_airports.png")
    print("charts written")


if __name__ == "__main__":
    main()
