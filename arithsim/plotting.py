from matplotlib.figure import Figure


def make_fig(ranked, title=""):
    """Delay-vs-area scatter, colour = power, red ring = Pareto-optimal."""
    fig = Figure(figsize=(8, 5.5)); ax = fig.subplots()
    sc = ax.scatter([r["area_um2"] for r in ranked], [r["delay_ps"] for r in ranked],
                    c=[r["power_uW"] for r in ranked], s=70, cmap="viridis",
                    edgecolors=["red" if r["pareto"] else "none" for r in ranked], linewidths=1.8)
    for r in ranked:
        ax.annotate(r["arch"], (r["area_um2"], r["delay_ps"]), fontsize=7,
                    xytext=(4, 4), textcoords="offset points")
    ax.set_xlabel("area (um2)"); ax.set_ylabel("delay (ps)")
    ax.set_title(f"{title}  (red ring = Pareto-optimal)".strip())
    fig.colorbar(sc, ax=ax, label="power (uW)"); fig.tight_layout()
    return fig