import csv
from math import isclose
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent
FLOWS = {1: "Трасса варианта 176", 2: "Эрланг-3", 3: "Простейший поток"}
LOADS = (0.50, 0.75, 0.95, 0.99)
COLORS = ("#1b6199", "#c55318", "#288263", "#765299")
METRICS = [
    ("waitMean_s", "Среднее время ожидания, с", 1),
    ("stayMean_s", "Среднее время пребывания, с", 1),
    ("lossProbability", "Доля потерянных заявок, %", 100),
    ("utilization", "Загрузка приборов, %", 100),
]


def read_measurements(path=ROOT / "results.csv"):
    with path.open(encoding="utf-8-sig", newline="") as source:
        for line, row in enumerate(csv.DictReader(source, delimiter=";"), start=2):
            d = {key: float(value) for key, value in row.items()}
            n, served, lost = int(d["nArrivals"]), d["served"], d["lost"]
            duration = d["duration_s"]
            busy = served * (d["stayMean_s"] - d["waitMean_s"])
            if not (n == d["arrived"] == served + lost and duration > 0 and
                    isclose(lost / n, d["lossProbability"], abs_tol=1e-8) and
                    isclose(served / duration, d["throughput_per_s"], abs_tol=1e-8) and
                    isclose(busy / (duration * d["servers"]), d["utilization"], abs_tol=1e-8)):
                raise ValueError(f"{path.name}, строка {line}: проверьте баланс заявок и показатели")
            yield d


def read_runs(measurements=None):
    series = {(flow, rho): {} for flow in FLOWS for rho in LOADS}
    for d in read_measurements() if measurements is None else measurements:
        key = (int(d["flowType"]), round(d["rhoNom"], 8))
        n = int(d["nArrivals"])
        if key in series and d["queueCapacity"] == 2 and d["servers"] == 2:
            if n in series[key] and series[key][n] != d:
                raise ValueError(f"Разные прогоны для {key}, N={n}: разделите серии по seed")
            series[key][n] = d
    return series


def stable_step(a, b):
    return (abs(a["utilization"] - b["utilization"]) <= 0.01 and
            abs(a["lossProbability"] - b["lossProbability"]) <= 0.01 and
            all(a[m] > 0 and abs(b[m] / a[m] - 1) <= 0.05
                for m in ("waitMean_s", "stayMean_s")))


def first_stable(runs):
    for n in sorted(runs):
        if n % 4 == 0 and n // 4 >= 300 and n // 4 in runs and n // 2 in runs:
            if stable_step(runs[n // 4], runs[n // 2]) and stable_step(runs[n // 2], runs[n]):
                return n
    return None


def draw(series, common_n, out, flow=None, extension="png"):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2), layout="constrained")
    for ax, (metric, title, scale) in zip(axes.flat, METRICS):
        if flow is not None:
            for rho, color, marker in zip(LOADS, COLORS, ("o", "s", "^", "D")):
                runs = series[flow, rho]
                x = sorted(runs)
                ax.plot(x, [runs[n][metric] * scale for n in x], marker=marker,
                        ms=3.8, color=color, label=f"ρ = {rho:.2f}".replace(".", ","))
            ax.set_xscale("log")
            ax.set_xticks([10, 100, 1000, 10000, 50000], ["10", "100", "1 000", "10 000", "50 000"])
            ax.set_xlabel("Число поступивших заявок (логарифмическая шкала)")
        else:
            for f, color, marker in zip(FLOWS, COLORS, ("o", "s", "^")):
                y = [series[f, rho][common_n][metric] * scale for rho in LOADS]
                ax.plot(LOADS, y, marker=marker, color=color, label=FLOWS[f])
            ax.set_xticks(LOADS)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.2f}".replace(".", ",")))
            ax.set_xlabel("Номинальная нагрузка ρ")
        ax.set_title(title, loc="left")
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0, 0].legend(fontsize=9, framealpha=0.93)
    if flow is None:
        title = f"Сравнение входных потоков при {common_n:,} поступлениях".replace(",", " ")
        filename = "flows"
    else:
        flow_names = {1: "трассы варианта 176", 2: "потока Эрланга третьего порядка", 3: "простейшего потока"}
        title = f"Результаты прогонов разной длины для {flow_names[flow]}"
        filename = f"stability_{flow}"
    if extension == "png":
        fig.suptitle(title, fontsize=15)
    metadata = {"Date": None} if extension == "svg" else None
    fig.savefig(out / f"{filename}.{extension}", dpi=180, metadata=metadata)
    plt.close(fig)


def main():
    series = read_runs()
    common = set.intersection(*(set(runs) for runs in series.values()))
    if not common:
        raise ValueError("Нет общей длины для сравнения всех 12 сценариев")
    common_n = max(common)
    out = ROOT / "figures"
    out.mkdir(exist_ok=True)
    for key, runs in series.items():
        print(f"Поток {key[0]}, ρ={key[1]:.2f}: первое устойчивое N = {first_stable(runs) or 'не достигнуто'}")
    for flow in FLOWS:
        draw(series, common_n, out, flow)
    draw(series, common_n, out)
    print(f"Сравнение при N={common_n}. Рисунки: {out}")


if __name__ == "__main__":
    main()
