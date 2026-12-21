"""Графики для п. 3.4 из проверенных результатов AnyLogic."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from analyze_service_laws import LAWS, POPULATIONS, ROOT, verified_runs

STYLES = [("#255d88", "o", "-"), ("#167554", "s", "--"), ("#ac4a20", "^", "-.")]


def figure(runs, title, panels, filename):
    fig, axes = plt.subplots(1, len(panels), figsize=(4.1 * len(panels), 4.2))
    fig.subplots_adjust(left=.08, right=.98, bottom=.26, top=.79, wspace=.34)
    fig.suptitle(title)
    for ax, (field, label, factor) in zip(axes, panels):
        for (law, name), (color, marker, style) in zip(LAWS.items(), STYLES):
            values = [factor * runs[law, m][field] for m in POPULATIONS]
            ax.plot(POPULATIONS, values, label=name, color=color, marker=marker,
                    linestyle=style, markersize=4)
        ax.set(title=label, xlabel="Число заявок M", xticks=list(POPULATIONS))
        ax.set_ylim(bottom=0)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))
        ax.grid(axis="y", alpha=.22)
        ax.spines[["top", "right"]].set_visible(False)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center",
               ncol=3, frameon=False)
    out = ROOT / "figures" / filename
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=190)
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    runs = verified_runs()
    figure(runs, "Замкнутая сеть М2 · 5 000 циклов на прогон", [
        ("throughput_per_s", "Производительность, циклов/с", 1),
        ("wait_per_cycle_s", "Ожидание за цикл, с", 1),
        ("stay_per_cycle_s", "Пребывание за цикл, с", 1),
    ], "service_laws_network.png")
    figure(runs, "Узел 2 · влияние разброса длительности обслуживания", [
        ("Lq2", "Средняя длина очереди, заявок", 1),
        ("u2", "Средняя загрузка прибора, %", 100),
    ], "service_laws_node2.png")
