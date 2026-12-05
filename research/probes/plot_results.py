"""Draws results/summary.png (P1 to P4) and summary2.png (P6 to P11) from the probe results."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common import RESULTS, load

INK, MAIN, WARN, MUTE = "#1f2933", "#1b6ca8", "#c8501e", "#9aa5b1"
plt.rcParams.update({
    "font.size": 10, "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": MUTE,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
    "axes.titlesize": 11, "axes.titleweight": "bold", "xtick.color": INK, "ytick.color": INK,
})
fig, ax = plt.subplots(2, 2, figsize=(12, 8.6))

a = ax[0, 0]
rows = load("p1_scale")["rows"]
for dt, c in ((0.01, MAIN), (0.05, MUTE)):
    r = [x for x in rows if x["model"] == "collision_free_speed" and x["dt_s"] == dt]
    a.plot([x["agents"] for x in r], [x["wall_per_sim_s"] for x in r], "o-", color=c)
    a.annotate(f"time step {dt} s", (r[-1]["agents"], r[-1]["wall_per_sim_s"]),
               xytext=(-8, 6), textcoords="offset points", ha="right", color=c)
a.axhline(1, color=WARN, lw=1, ls="--")
a.text(10000, 1.4, "real time", color=WARN, ha="right")
a.set(title="P1  Full building, one core", xlabel="people in the building",
      ylabel="computing seconds per simulated second", ylim=(0, None), xlim=(0, 10400))

a = ax[0, 1]
rows = [x for x in load("p2_door")["rows"] if x["model"] == "collision_free_speed" and x["dt_s"] == 0.01]
for r, c, dy in ((0.20, WARN, -16), (0.15, MAIN, 9)):
    s = [x for x in rows if x["radius_m"] == r]
    a.plot([x["door_m"] for x in s], [x["specific_flow_per_m_s"] for x in s], "o-", color=c)
    a.annotate(f"body radius {r:.2f} m", (s[-1]["door_m"], s[-1]["specific_flow_per_m_s"]),
               xytext=(0, dy), textcoords="offset points", ha="right", color=c)
    for x in s:
        if x["jammed_runs"]:
            a.annotate(f"{x['jammed_runs']} of {x['runs']} runs froze",
                       (x["door_m"], x["specific_flow_per_m_s"]),
                       xytext=(0, -62 if x["door_m"] < 0.9 else -40), textcoords="offset points",
                       color=c, fontsize=9, arrowprops={"arrowstyle": "-", "color": c, "lw": 0.6})
a.set(title="P2  Flow through one door", xlabel="door width, m",
      ylabel="people per metre of door per second", ylim=(0, 2), xlim=(0.7, 2.5))

a = ax[1, 0]
rows = {x["treatment"]: x for x in load("p3_floors")["rows"]}
names = [("door_is_exit", "stair door counts as exit"), ("linked", "floors linked, no stair flow limit"),
         ("linked_capped", "floors linked, stair flow limit"), ("unfolded", "stair fully simulated")]
vals = [rows[k]["upper_floor_clear_s"] for k, _ in names]
a.barh([n for _, n in names], vals, color=[WARN, MUTE, MAIN, INK], height=0.6)
for i, v in enumerate(vals):
    a.text(v + 2, i, f"{v:.0f} s", va="center")
a.invert_yaxis()
a.set(title="P3  Time to clear the upper of two floors", xlabel="seconds (mean of 5 runs)",
      xlim=(0, max(vals) * 1.15))

a = ax[1, 1]
rows = [x for x in load("p4_scatter")["rows"] if x["median_dose"] <= 0.5]
xs = range(len(rows))
for k, lab, c, off in (("everyone_identical", "everyone identical (the default today)", WARN, -0.27),
                       ("threshold_scatter", "personal tolerance varies (pyFDS-Evac option)", MUTE, 0),
                       ("plus_correlation", "and slow walkers are more vulnerable (assumed)", MAIN, 0.27)):
    bars = a.bar([x + off for x in xs], [r[k] for r in rows], width=0.25, color=c, label=lab)
    for b, r in zip(bars, rows):
        a.text(b.get_x() + b.get_width() / 2, b.get_height() + 4, f"{r[k]:.0f}", ha="center", fontsize=9)
a.set_xticks(list(xs), [r["median_dose"] for r in rows])
a.legend(frameon=False, loc="upper left")
a.set(title="P4  Incapacitated per 1000 people, same smoke", ylim=(0, 390),
      xlabel="toxic dose of the median person (1 = half collapse)", ylabel="people")

fig.tight_layout(h_pad=2.5, w_pad=2.5)
fig.savefig(RESULTS / "summary.png", dpi=130)
print("wrote", RESULTS / "summary.png")

fig, ax = plt.subplots(2, 2, figsize=(12, 8.6))

a = ax[0, 0]
d = load("p6_body")
xs = sorted(float(k) for k in d["mean_flow_by_radius"])
a.plot(xs, [d["mean_flow_by_radius"][str(x)] for x in xs], "o-", color=MAIN)
a.axhline(d["target_flow_per_m_s"], color=WARN, lw=1, ls="--")
a.text(0.2, d["target_flow_per_m_s"] + 0.02, "value FDS+Evac uses for doors", color=WARN, ha="right")
a.set(title="P6  Body size decides door flow", xlabel="body radius in the model, m",
      ylabel="people per metre of door per second", ylim=(0.6, 1.7))

a = ax[0, 1]
rows = load("p7_stairs")["buildings"]
for turn, c, lab in ((False, MAIN, "straight stair"), (True, WARN, "turning stair")):
    r = [x for x in rows if x["turn"] == turn]
    a.plot([x["empty_full_s"] for x in r], [x["empty_linked_s"] for x in r], "o", color=c, label=f"{lab}, building empty")
    a.plot([x["top_clear_full_s"] for x in r], [x["top_clear_linked_s"] for x in r], "o", mfc="none", color=c,
           label=f"{lab}, top floor clear")
a.plot([50, 330], [50, 330], color=MUTE, lw=1)
a.text(262, 268, "perfect", color=INK, rotation=37, ha="right")
a.legend(frameon=False, loc="upper left")
a.set(title="P7  Linked floors against the fully simulated stair", xlabel="stair fully simulated, s",
      ylabel="floors linked, s", xlim=(50, 330), ylim=(50, 330))

a = ax[1, 0]
d = load("p9_search")
mean = lambda m: [sum(r) / len(r) for r in d["scores"][m]]
q, t = mean("quick"), mean("detailed")
a.plot(q, t, "o", color=MUTE, ms=4)
top = sorted(range(len(q)), key=q.__getitem__)[:12]
a.plot([q[i] for i in top], [t[i] for i in top], "o", color=MAIN, ms=5)
b = min(range(len(t)), key=t.__getitem__)
a.plot(q[b], t[b], "o", color=WARN, ms=8)
a.annotate("best of all 120", (q[b], t[b]), xytext=(12, -4), textcoords="offset points", color=WARN)
a.text(0.03, 0.92, "blue: the 12 the quick model would keep", transform=a.transAxes, color=MAIN)
a.set(title="P9  120 ways to place three exits", xlabel="quick model: seconds until 95 % are out",
      ylabel="detailed model: seconds until 95 % are out", ylim=(110, None))

a = ax[1, 1]
rows = load("p11_habit")["rows"]
label = {"nearest": "nearest door", "known": "doors they probably know", "front_only": "back the way they came"}
names = [label.get(r["rule"]) or f"known, or within {r['see_m']} m" for r in rows]
vals = [r["row_mismatch"] for r in rows]
p5 = load("p5_pyfds_evac")["station_clear_air"]["row_mismatch_0_to_1"]
a.barh(names + ["pyFDS-Evac, no fire (P5)"], vals + [p5],
       color=[MAIN if r["rule"] == "known" else MUTE for r in rows] + [INK], height=0.6)
for i, v in enumerate(vals + [p5]):
    a.text(v + 0.006, i, f"{v:.2f}", va="center")
a.axvline(0.079, color=WARN, lw=1, ls="--")
a.text(0.084, -0.62, "a perfect model", color=WARN, va="center")
a.invert_yaxis()
a.set(title="P11  Station nightclub: which door?", xlabel="mismatch with the witness record (lower is better)",
      xlim=(0, 0.58), ylim=(6.5, -0.85))

fig.tight_layout(h_pad=2.5, w_pad=2.5)
fig.savefig(RESULTS / "summary2.png", dpi=130)
print("wrote", RESULTS / "summary2.png")
