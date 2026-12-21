"""Измерения замкнутой М2 для отчёта. Запуск: python3 UIR3.2_closed/build_report.py."""
import json
from math import isclose, sqrt
from pathlib import Path
from xml.etree import ElementTree

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.ticker import FuncFormatter

from analyze_service_laws import POPULATIONS, verified_runs
from compare_networks import SERVICE, SERVERS, VISITS, compare, node_waits, open_exponential, write_pairs
from plot_bottleneck import read_runs
from plot_throughput import critical_population, read_throughput

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "report"
FIG = REPORT / "figures"
COLORS = ("#204968", "#a34820", "#268070")
STYLES = ("o-", "s--", "^-.")
LAWS = ("Экспоненциальный", "Эрланга 2-го порядка", "Гиперэкспоненциальный")
X, W, T = "throughput_per_s", "wait_per_cycle_s", "stay_per_cycle_s"


def fmt(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def form1(runs, populations):
    data = [runs[0, m] for m in populations]
    rows = [
        [fmt(sum(r[f"Lq{i}"] for i in range(1, 5)), 3) for r in data],
        [str(m) for m in populations],
        [fmt(r[W]) for r in data], [fmt(r[T]) for r in data],
        [fmt(r[X], 5) for r in data],
    ]
    return {"header": list(map(str, populations)), "rows": rows}


def form2(r):
    util = [r[f"u{i}"] for i in range(1, 5)]
    queues = [r[f"Lq{i}"] for i in range(1, 5)]
    busy = [u * c for u, c in zip(util, SERVERS)]
    # В CSV записан поток циклов. Узловой поток оцениваем по числу посещений за цикл.
    flows = [v * r[X] for v in VISITS]
    waits = [n / x for n, x in zip(queues, flows)]
    stays = [(q + b) / x for q, b, x in zip(queues, busy, flows)]
    for node_times, network_time in [(waits, r[W]), (stays, r[T])]:
        if not isclose(sum(v * t for v, t in zip(VISITS, node_times)), network_time):
            raise ValueError("Узловые оценки не согласуются со временем цикла")
    rows = [
        [fmt(100 * u) for u in [*util, sum(busy) / sum(SERVERS)]],
        [fmt(q, 3) for q in [*queues, sum(queues)]],
        [fmt(x, 5) for x in [*flows, r[X]]],
        [fmt(t) for t in [*waits, r[W]]],
        [fmt(t) for t in [*stays, r[T]]],
    ]
    return {"duration": fmt(r["duration_s"]), "rows": rows}


def open_form(rates):
    waits, stays = zip(*(open_exponential(rate) for rate in rates))
    return {
        "header": [fmt(rate, 5) for rate in rates],
        "rows": [[fmt(x*w, 3) for x, w in zip(rates, waits)],
                 [fmt(x*t, 3) for x, t in zip(rates, stays)],
                 [fmt(w) for w in waits], [fmt(t) for t in stays],
                 [fmt(x, 5) for x in rates]],
    }


def single_job_cv(service_cv):
    # При М=1 за каждым незавершающим выходом из У1 следует один обход.
    mean_branch = (SERVICE[1] + SERVICE[2]) / 2
    branch_var = ((SERVICE[1] * service_cv)**2 + SERVICE[2]**2) / 2
    branch_var += ((SERVICE[1] - SERVICE[2]) / 2)**2
    mean_loop = SERVICE[0] + mean_branch + SERVICE[3]
    loop_var = SERVICE[0]**2 + branch_var + SERVICE[3]**2
    # Число обходов до завершения геометрическое, его среднее 1, дисперсия 2.
    cycle_var = SERVICE[0]**2 + loop_var + 2 * mean_loop**2
    return sqrt(cycle_var) / (SERVICE[0] + mean_loop)


def open_nodes(rate):
    waits = node_waits(rate)
    throughputs = [rate*v for v in VISITS]
    busy = [x*b for x, b in zip(throughputs, SERVICE)]
    util = [n/c for n, c in zip(busy, SERVERS)]
    stays = [w+b for w, b in zip(waits, SERVICE)]
    queues = [w*x for w, x in zip(waits, throughputs)]
    populations = [t*x for t, x in zip(stays, throughputs)]
    w_net, t_net = open_exponential(rate)
    return [
        [fmt(100*u) for u in [*util, sum(busy)/sum(SERVERS)]],
        [fmt(q, 3) for q in [*queues, sum(queues)]],
        [fmt(n, 3) for n in [*populations, sum(populations)]],
        [fmt(w) for w in [*waits, w_net]],
        [fmt(t) for t in [*stays, t_net]],
    ]


def graph_m2(closed=True):
    fig, ax = plt.subplots(figsize=(7.2, 2.75))
    fig.subplots_adjust(left=.005, right=.995, top=.985, bottom=.015)
    ax.set(xlim=(-.04, 10.3), ylim=(-.03, 3.82))
    ax.axis("off")

    def node(x, y, width, name, params=""):
        height = .81 if params else .60
        ax.add_patch(FancyBboxPatch((x-width/2, y-height/2), width, height,
                                    boxstyle="round,pad=0.035,rounding_size=0.08",
                                    lw=1.2, ec=COLORS[0], fc="#f3f6f8", zorder=3))
        ax.text(x, y+(.15 if params else 0), name, ha="center", va="center",
                fontsize=12, weight="bold", zorder=4)
        if params:
            ax.text(x, y-.16, params, ha="center", va="center", fontsize=10, zorder=4)

    def route(points, label, label_at):
        for a, b in zip(points[:-2], points[1:-1]):
            ax.plot([a[0], b[0]], [a[1], b[1]], color=COLORS[0], lw=1.35)
        ax.add_patch(FancyArrowPatch(*points[-2:], arrowstyle="-|>", shrinkA=0, shrinkB=0,
                                     mutation_scale=13, color=COLORS[0], lw=1.35))
        ax.text(*label_at, label, ha="center", va="center", fontsize=10,
                bbox=dict(edgecolor="none", facecolor="white", pad=1))

    node(.62, 2.0, 1.05, "«0»" if closed else "Вход")
    node(2.85, 2.0, 1.95, "У1", "1 / 5 / 2")
    node(6.0, 2.95, 2.1, "У2", "1 / 8,5 / 0,5")
    node(6.0, 1.22, 2.1, "У3", "1 / 5 / 0,5")
    node(9.12, 2.0, 1.95, "У4", "4 / 15 / 1")
    route([(1.18, 2.0), (1.83, 2.0)], "1" if closed else "λ", (1.51, 1.81))
    if closed:
        route([(2.85, 2.46), (2.85, 3.53), (.62, 3.53), (.62, 2.36)], "0,50", (1.65, 3.54))
    else:
        node(.68, 3.37, 1.27, "Выход")
        route([(2.85, 2.46), (2.85, 3.37), (1.38, 3.37)], "0,50", (2.15, 3.58))
    route([(3.85, 2.18), (4.90, 2.93)], "0,25", (4.20, 2.74))
    route([(3.85, 1.82), (4.90, 1.23)], "0,25", (4.19, 1.33))
    route([(7.09, 2.95), (8.10, 2.18)], "1", (7.70, 2.79))
    route([(7.09, 1.22), (8.10, 1.82)], "1", (7.70, 1.39))
    route([(9.12, 1.55), (9.12, .31), (2.85, .31), (2.85, 1.55)], "1", (5.99, .31))
    save(fig, "network" if closed else "network_open")


def save(fig, name):
    fig.savefig(FIG / (name + ".svg"), metadata={"Date": None})
    plt.close(fig)


def axes_style(ax):
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}".replace(".", ",")))
    ax.grid(axis="y", color="#d4d7da", lw=.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)


def throughput(series, critical, capacity):
    fig, ax = plt.subplots(figsize=(7.1, 2.95), layout="constrained")
    ax.plot(POPULATIONS, [series[m] for m in POPULATIONS], STYLES[0], color=COLORS[0],
            lw=1.8, markersize=4, label="Модель")
    ax.axhline(capacity, ls="--", color=COLORS[1], label="Расчётный предел")
    ax.annotate(f"M* = {critical}", (critical, series[critical]), (critical-.1, .077),
                arrowprops=dict(arrowstyle="->", color=COLORS[0]), ha="center")
    ax.set(xticks=list(POPULATIONS), ylim=(.022, .110), xlabel="Число заявок",
           ylabel="Производительность, циклов/с")
    ax.legend(loc="lower right", frameon=False)
    axes_style(ax)
    save(fig, "throughput")


def bottleneck(runs):
    fig, axes = plt.subplots(1, 2, figsize=(7.3, 3.15), layout="constrained")
    labels = ("Исходная\nсеть", "Ускорение\nУ1", "Три прибора\nв У1")
    for i, (key, name) in enumerate([(W, "Ожидание"), (T, "Пребывание")]):
        axes[0].bar([j+(i-.5)*.35 for j in range(3)], [r[key] for r in runs],
                    width=.34, color=COLORS[i], label=name)
    axes[0].set(xticks=range(3), xticklabels=labels, ylabel="Время за цикл, с")
    for i in range(3):
        axes[1].bar([j+(i-1)*.24 for j in range(4)], [100*runs[i][f"u{j}"] for j in range(1,5)],
                    width=.23, color=COLORS[i], label=labels[i].replace("\n", " "))
    axes[1].set(xticks=range(4), xticklabels=("У1", "У2", "У3", "У4"), ylabel="Загрузка, %")
    for ax in axes:
        axes_style(ax)
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.24), frameon=False, fontsize=9)
    save(fig, "bottleneck")


def service_laws(runs, metrics, figure_name):
    rows = len(metrics) // 2
    fig, axes = plt.subplots(rows, 2, figsize=(7.3, 2.35 * rows + .85))
    fig.subplots_adjust(top=.91, left=.10, right=.98, bottom=.24 if rows == 2 else .36,
                        hspace=.58, wspace=.34)
    for ax, (key, label) in zip(axes.flat, metrics):
        for law in range(3):
            ys = []
            for m in POPULATIONS:
                r = runs[law, m]
                y = sum(r[f"Lq{i}"] for i in range(1, 5)) if key == "queues" else r[key]
                ys.append(100 * y if key == "u2" else y)
            ax.plot(POPULATIONS, ys, STYLES[law], ms=4, color=COLORS[law], lw=1.5,
                    label=LAWS[law])
        ax.set_title(label, fontsize=11)
        ax.set(xticks=list(POPULATIONS), xlabel="Число заявок")
        axes_style(ax)
    fig.legend(*axes.flat[0].get_legend_handles_labels(), loc="lower center", ncol=2,
               frameon=False, fontsize=10)
    save(fig, figure_name)


def compare_plot(pairs):
    base = sorted((r for r in pairs if r["lawU2"] == 0), key=lambda r: r["lambda_per_s"])
    rates = [r["lambda_per_s"] for r in base]
    fig, ax = plt.subplots(figsize=(7.2, 3.05), layout="constrained")
    ax.plot(rates, [r["closed_T_s"] for r in base], "o", color=COLORS[0],
            label="Замкнутая сеть, AnyLogic", zorder=3)
    # Равномерная сетка даёт гладкую расчётную кривую даже вблизи насыщения.
    grid = [min(rates) + (max(rates)-min(rates))*i/450 for i in range(451)]
    ax.plot(grid, [open_exponential(x)[1] for x in grid], color=COLORS[1],
            label="Разомкнутая сеть, расчёт")
    ax.scatter(rates, [r["open_T_Jackson_s"] for r in base], color=COLORS[1], s=14)
    ax.set_yscale("log")
    ax.set_yticks([30, 60, 100, 200, 500, 1000, 2000])
    ax.set_xlabel("Интенсивность, заявок/с (разомкнутая) или циклов/с (замкнутая)")
    ax.set_ylabel("Пребывание, с")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: fmt(x)))
    axes_style(ax)
    ax.legend(frameon=False, loc="upper left")
    save(fig, "comparison")


def main():
    FIG.mkdir(exist_ok=True, parents=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.hashsalt": "uir32"})
    runs = verified_runs()
    series = read_throughput()
    critical = critical_population(series)
    if critical is None:
        raise ValueError("В текущей серии критическое число заявок не установлено")
    cases = read_runs()
    if any(r["M"] != critical for r in cases):
        raise ValueError("Пункт 3.2 выполнен при другом числе заявок")
    model = ElementTree.parse(ROOT / "UIR3.2_closed.alp")
    bodies = {f.findtext("Name"): f.findtext("Body") for f in model.iter("Function")}
    stop = model.findtext(".//EmbeddedObject[Name='route0']/Parameters/Parameter[Name='onExitTrue']/Value/Code")
    population = list(POPULATIONS)
    pairs = compare(runs)
    write_pairs(pairs)
    data = {
        "critical": critical,
        "form1": [form1(runs, population[:5]), form1(runs, population[5:])],
        "busy_cv_u2": [fmt(sqrt((1-runs[law, critical]["u2"])/runs[law, critical]["u2"]), 3)
                       for law in range(3)],
        "single_cv": [fmt(single_job_cv(cv), 3) for cv in (1, 1/sqrt(2), 2)],
        "law_critical": [critical_population({m: runs[law, m][X] for m in POPULATIONS})
                         for law in range(3)],
        "open_nodes": open_nodes(series[critical]),
        "open_form": open_form([.08, .09, .095, series[critical]]),
        "form2": [form2(runs[law, critical]) for law in range(3)],
        "law_code": bodies["sampleServiceU2"], "stop_code": stop,
        "startup_code": model.findtext(".//StartupCode"),
    }
    (REPORT / "tables.json").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n",
                                        encoding="utf-8")
    capacity = min(c / (v * b) for c, v, b in zip(SERVERS, VISITS, SERVICE))
    graph_m2()
    graph_m2(closed=False)
    throughput(series, critical, capacity)
    bottleneck(cases)
    service_laws(runs, [(X, "Производительность, циклов/с"), (W, "Ожидание за цикл, с"),
                        (T, "Пребывание за цикл, с"), ("queues", "Очереди в сети, заявок")],
                 "service_laws")
    service_laws(runs, [("Lq2", "Очередь в У2, заявок"), ("u2", "Загрузка У2, %")], "node2")
    compare_plot(pairs)


if __name__ == "__main__":
    main()
