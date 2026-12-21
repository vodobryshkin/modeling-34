"""График производительности замкнутой сети М2 по результатам AnyLogic."""

import csv
from math import isclose
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter


ROOT = Path(__file__).resolve().parent
CYCLES = 5000
TOLERANCE = 0.02


def read_throughput():
    runs = {}
    with (ROOT / "results.csv").open(encoding="utf-8-sig", newline="") as source:
        for line, row in enumerate(csv.DictReader(source, delimiter=";"), start=2):
            if int(row["cycleLimit"]) != CYCLES:
                continue
            m = int(row["M"])
            completed = int(row["completedCycles"])
            duration = float(row["duration_s"])
            if not (m == int(row["created"]) == int(row["inNetwork"])
                    and completed == CYCLES and duration > 0):
                raise ValueError(f"Проверьте баланс и длину прогона в строке {line}")
            throughput = completed / duration
            if not isclose(throughput, float(row["throughput_per_s"])):
                raise ValueError(f"Не сходится производительность в строке {line}")
            if m in runs and runs[m] != throughput:
                raise ValueError(f"Для M={m} есть разные замеры. Разделите серии.")
            runs[m] = throughput
    if not runs:
        raise ValueError(f"В results.csv нет прогонов на {CYCLES} циклов")
    return runs


def critical_population(runs):
    # Минимум два перехода подряд. Все последующие проверенные шаги тоже в допуске.
    last = max(runs)
    for start in sorted(runs):
        if last - start < 2:
            break
        if all(m in runs and m + 1 in runs
               and abs(runs[m + 1] / runs[m] - 1) <= TOLERANCE
               for m in range(start, last)):
            return start
    return None


def main():
    runs = read_throughput()
    population = sorted(runs)
    fig, ax = plt.subplots(figsize=(8, 4.8), layout="constrained")
    ax.plot(population, [runs[m] for m in population], "o-", color="#216496")
    critical = critical_population(runs)
    if critical is not None:
        ax.axvline(critical, color="#965129", linestyle="--", linewidth=1.3,
                   label=f"M* = {critical} при допуске {TOLERANCE:.0%}")
        ax.legend(loc="lower right", frameon=False)
    ax.set_title(f"Замкнутая сеть М2 · {CYCLES:,} циклов на прогон".replace(",", " "))
    ax.set_xlabel("Число циркулирующих заявок M")
    ax.set_ylabel("Производительность X(M), циклов/с")
    ax.set_xticks(population)
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.2f}".replace(".", ",")))
    ax.grid(axis="y", alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)
    output = ROOT / "figures" / "throughput.png"
    output.parent.mkdir(exist_ok=True)
    fig.savefig(output, dpi=180)
    plt.close(fig)
    print(output)


if __name__ == "__main__":
    main()
