"""Проверка и сравнение трёх прогонов замкнутой сети М2 по п. 3.2."""

import csv
from math import isclose
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


ROOT = Path(__file__).resolve().parent
SCENARIOS = {
    (5.0, 1): "Исходная сеть",
    (5.0 / 3, 1): "У1 втрое быстрее",
    (5.0, 3): "У1 с тремя приборами",
}
COLORS = ["#516679", "#167368", "#b36223"]


def read_runs():
    runs = {}
    with (ROOT / "results_3_2.csv").open(encoding="utf-8-sig", newline="") as source:
        for line, row in enumerate(csv.DictReader(source, delimiter=";"), start=2):
            r = {key: float(value) for key, value in row.items()}
            if r["M"] != 6 or r["completedCycles"] != 5000:
                continue
            key = (r["b1_s"], r["c1"])
            if key not in SCENARIOS:
                continue
            if r["duration_s"] <= 0:
                raise ValueError(f"Строка {line}: неверная длительность")
            x = r["completedCycles"] / r["duration_s"]
            queues = sum(r[f"Lq{i}"] for i in range(1, 5))
            busy = r["c1"] * r["u1"] + r["u2"] + r["u3"] + 4 * r["u4"]
            if not (r["inNetwork"] == r["M"] and isclose(queues + busy, r["M"])
                    and isclose(x, r["throughput_per_s"])
                    and isclose(queues / x, r["wait_per_cycle_s"])
                    and isclose(r["M"] / x, r["stay_per_cycle_s"])):
                raise ValueError(f"Строка {line}: не сошлись баланс или показатели")
            if key in runs and runs[key] != r:
                raise ValueError(f"Строка {line}: разные результаты для {SCENARIOS[key]}")
            runs[key] = r
    for key, name in SCENARIOS.items():
        if key not in runs:
            raise ValueError(f"Нет результата для варианта «{name}»")
    return [runs[key] for key in SCENARIOS]


def plot(runs):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5), layout="constrained")
    fig.suptitle("Устранение узкого места в замкнутой сети М2\n"
                 "6 заявок · 5 000 циклов на прогон")
    for ax, field, title, digits in (
        (axes[0, 0], "throughput_per_s", "Производительность, циклов/с", 4),
        (axes[0, 1], "wait_per_cycle_s", "Ожидание за цикл, с", 2),
        (axes[1, 0], "stay_per_cycle_s", "Пребывание за цикл, с", 2),
    ):
        values = [r[field] for r in runs]
        bars = ax.barh(range(3), values, color=COLORS, height=0.55)
        ax.bar_label(bars, labels=[f"{v:.{digits}f}".replace(".", ",") for v in values],
                     padding=4)
        ax.set_yticks(range(3), list(SCENARIOS.values()))
        ax.invert_yaxis()
        ax.set_xlim(0, max(values) * 1.27)
        ax.set_title(title)
    ax = axes[1, 1]
    for index, (r, name) in enumerate(zip(runs, SCENARIOS.values())):
        ax.bar([i + (index - 1) * 0.25 for i in range(1, 5)],
               [r[f"u{i}"] for i in range(1, 5)], width=0.24,
               color=COLORS[index], label=name)
    ax.set_xticks(range(1, 5), ["У1", "У2", "У3", "У4"])
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    ax.set_title("Средняя загрузка приборов")
    ax.legend(fontsize=8, loc="upper right", frameon=False)
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
    out = ROOT / "figures" / "bottleneck.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


if __name__ == "__main__":
    runs = read_runs()
    fields = ["throughput_per_s", "wait_per_cycle_s", "stay_per_cycle_s"]
    print("Сценарий | X, циклов/с | W, с | T, с | ΔX, % | ΔW, % | ΔT, %")
    for name, r in zip(SCENARIOS.values(), runs):
        changes = [100 * (r[f] / runs[0][f] - 1) for f in fields]
        print(f"{name} | {r[fields[0]]:.5f} | {r[fields[1]]:.2f} | {r[fields[2]]:.2f}"
              + "".join(f" | {change:+.2f}" for change in changes))
    print(plot(runs))
