"""Из каталога проекта: python3 UIR3.1/build_report_data.py (нужен matplotlib)."""
import json
from math import sqrt
from statistics import correlation, mean, stdev

import matplotlib
import matplotlib.pyplot as plt

from plot_results import COLORS, FLOWS, LOADS, ROOT, draw, first_stable, read_measurements, read_runs

REPORT = ROOT / "report"
NAMES = {1: "Т", 2: "А", 3: "П"}


def fmt(value, digits):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")


def rows_for_length(run, previous):
    """Графы формы 2 со стр. 7 и дополнительные показатели по тем же заявкам."""
    m = run["served"]
    p = run["lossProbability"]
    wait, wait_sd = run["waitMean_s"], run["waitSD_s"]
    stay, stay_sd = run["stayMean_s"], run["staySD_s"]
    rate = run["throughput_per_s"]
    # В числовом примере формы 2 знаменатель П и О — текущая оценка.
    def change(field):
        current = run[field]
        if previous is None or current == 0:
            return None
        return 100 * abs(current - previous[field]) / current

    half_width = 1.96 * wait_sd / sqrt(m) if m > 1 else None
    n = fmt(run["arrived"], 0)
    main = [n, fmt(run["lost"], 0), fmt(p, 4), fmt(change("lossProbability"), 1),
            fmt(rate * wait, 3), fmt(run["utilization"], 4), fmt(wait, 2),
            fmt(change("waitMean_s"), 1), fmt(wait_sd, 2), fmt(half_width, 2),
            fmt(100 * half_width / wait if wait and half_width is not None else None, 2)]
    extra = [n, fmt(m, 0), fmt(stay, 2), fmt(stay_sd, 2),
             fmt(wait_sd / wait if wait else None, 2), fmt(stay_sd / stay if stay else None, 2),
             fmt(run.get("duration_s"), 1), fmt(rate, 6)]
    return main, extra


def parameters(number, run, flow, cv):
    return [str(number), fmt(run["servers"], 0), fmt(run["queueCapacity"], 0),
            fmt(run["meanGap_s"], 2), flow, fmt(run["meanService_s"], 3), cv]


def control_tables(runs):
    # Отбираем именно два сохранённых контрольных опыта, описанных в этой части.
    tables = []
    for number, (mode, n) in enumerate(((4, 300), (5, 10)), start=14):
        candidates = [r for r in runs if r["flowType"] == mode and r["arrived"] == n
                      and r["servers"] == 1 and r["queueCapacity"] >= n
                      and r["meanGap_s"] == 20 and r["meanService_s"] == 10]
        if len(candidates) != 1:
            raise ValueError(f"Для контроля {mode}, N={n} ожидается одна исходная строка")
        r = candidates[0]
        b, a = r["meanService_s"], r["meanGap_s"]
        cv = 1 if mode == 4 else 0
        rho = b / a
        wait = rho * b * (1 + cv ** 2) / (2 * (1 - rho))
        ref = [rho, 1 / a, wait, wait + b]
        obs = [r[key] for key in ("utilization", "throughput_per_s", "waitMean_s", "stayMean_s")]
        table, extra = rows_for_length(r, None)
        tables.append(dict(name="M/M/1" if mode == 4 else "M/D/1",
                           params=parameters(number, r, "П", str(cv)), rows=[table], extra=[extra],
                           reference=[fmt(x, p) for x, p in zip(ref, (4, 5, 3, 3))],
                           observed=[fmt(x, p) for x, p in zip(obs, (4, 5, 3, 3))],
                           delta=[fmt(100 * (y / x - 1), 2) for x, y in zip(ref, obs)]))
    return tables


def baseline_tables():
    # Значения со стр. 21–22 УИР-2 и из «Контрольный прогон.md».
    # Ранний прогон сохранён отдельно, значения опубликованы с округлением.
    ref = [93.987, 53.006, 13.84914, 33.84914, 0.09399]
    run = dict(arrived=50000, lost=26913, served=23087, utilization=0.94359,
               lossProbability=26913 / 50000, waitMean_s=14.293, waitSD_s=17.362,
               stayMean_s=34.711, staySD_s=37.970, throughput_per_s=0.092431)
    obs = [100 * run["utilization"], 100 * run["lossProbability"], run["waitMean_s"],
           run["stayMean_s"], run["throughput_per_s"]]
    digits = [(3, 3), (3, 3), (5, 3), (5, 3), (5, 6)]
    comparisons = [[fmt(x, px), fmt(y, py), fmt(100 * (y / x - 1), 2)]
                   for x, y, (px, py) in zip(ref, obs, digits)]
    row, extra = rows_for_length(run, None)
    return dict(comparisons=comparisons, rows=[row], extra=[extra])


def plot_transition(series, output):
    """Одна нагрузка показывает ход средних, все 12 серий — выбор длины опыта."""
    fig, (means, lengths) = plt.subplots(2, 1, figsize=(7.6, 5.1), layout="constrained")
    names = ("Трасса", "Эрланг-3", "Простейший")
    for i, (flow, color, marker) in enumerate(zip(FLOWS, COLORS, ("o", "s", "^"))):
        runs = series[flow, 0.50]
        ns = sorted(runs)
        means.plot(ns, [runs[n]["waitMean_s"] for n in ns], color=color,
                   marker=marker, ms=4, label=names[i])
        for j, rho in enumerate(LOADS):
            threshold = first_stable(series[flow, rho])
            if threshold is not None:
                lengths.plot(j + 0.11 * (i - 1), threshold, marker=marker,
                             color=color, ms=8, linestyle="none")
    means.set(xscale="log", ylabel="Среднее время ожидания, с", xlabel="Число поступлений (логарифмическая шкала)")
    means.set_xticks([10, 100, 1000, 10000, 50000], ["10", "100", "1 000", "10 000", "50 000"])
    means.legend(loc="upper right", frameon=False, ncol=3, fontsize=10)
    means.set_ylim(0, means.get_ylim()[1] * 1.22)
    means.set_title("Среднее время ожидания при нагрузке 0,50", loc="left")
    lengths.set_yscale("log", base=2)
    ticks = (2400, 4800, 9600, 19200, 38400)
    lengths.set_yticks(ticks, [fmt(n, 0) for n in ticks])
    lengths.set_xticks(range(len(LOADS)), [fmt(rho, 2) for rho in LOADS])
    lengths.set(xlim=(-0.45, 3.45), ylim=(1800, 52000), ylabel="Число поступлений",
                xlabel="Номинальная нагрузка")
    lengths.set_title("Число заявок, при котором оценки стабилизировались", loc="left")
    for ax in (means, lengths):
        ax.grid(axis="y", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(output, metadata={"Date": None})
    plt.close(fig)


def main():
    measurements = list(read_measurements())
    series = read_runs(measurements)
    common_n = max(set.intersection(*(set(runs) for runs in series.values())))
    variants, summary, thresholds = [], [], []
    for flow in FLOWS:
        stable = [NAMES[flow]]
        for rho in LOADS:
            runs = series[flow, rho]
            r = runs[common_n]
            params = parameters(len(variants) + 1, r, NAMES[flow], "2,1 / 1")
            rows, extra = [], []
            previous = None
            for n, run in sorted(runs.items()):
                main_row, extra_row = rows_for_length(run, previous)
                rows.append(main_row)
                extra.append(extra_row)
                previous = run
            variants.append(dict(params=params, rho=fmt(rho, 2), rows=rows, extra=extra))
            stable.append(fmt(first_stable(runs), 0))
            summary.append([NAMES[flow], fmt(rho, 2), fmt(r["utilization"] * 100, 2),
                            fmt(r["lossProbability"] * 100, 2), fmt(r["waitMean_s"], 2),
                            fmt(r["stayMean_s"], 2), fmt(r["waitSD_s"] / r["waitMean_s"], 2),
                            fmt(r["staySD_s"] / r["stayMean_s"], 2)])
        thresholds.append(stable)

    border = []
    erlang = series[2, 0.5]
    for a, b in ((12500, 25000), (25000, 50000)):
        earlier, later = erlang[a], erlang[b]
        absolute = [fmt(100 * abs(later[k] - earlier[k]), 3)
                    for k in ("utilization", "lossProbability")]
        relative = [fmt(100 * abs(later[k] / earlier[k] - 1), 5)
                    for k in ("waitMean_s", "stayMean_s")]
        border.append([f"{fmt(a, 0)} → {fmt(b, 0)}", *absolute, *relative])

    trace = [float(s) for s in (ROOT / "variant_176.csv").read_text().splitlines() if s.strip()]
    trace_stats = dict(n=fmt(len(trace), 0), avg=fmt(mean(trace), 6),
                       cv=fmt(stdev(trace) / mean(trace), 6), first100=fmt(mean(trace[:100]), 2),
                       lag1=fmt(correlation(trace[:-1], trace[1:]), 3))
    loss_spreads = []
    for rho in (0.50, 0.95):
        losses = [series[flow, rho][common_n]["lossProbability"] for flow in FLOWS]
        loss_spreads.append(fmt(100 * (max(losses) - min(losses)), 2))
    trace_waits = [fmt(series[1, 0.50][n]["waitMean_s"], 2) for n in (10, 50, 100, 300)]
    data = dict(variants=variants, summary=summary, stable=thresholds, common=fmt(common_n, 0),
                loss_spreads=loss_spreads, trace_waits=trace_waits,
                border=border, baseline=baseline_tables(), controls=control_tables(measurements),
                trace=trace_stats)
    (REPORT / "tables.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")
    figures = REPORT / "figures"
    figures.mkdir(exist_ok=True)
    with matplotlib.rc_context({"svg.hashsalt": "uir31-report"}):
        plot_transition(series, figures / "transition.svg")
        for flow in FLOWS:
            draw(series, common_n, figures, flow=flow, extension="svg")
        draw(series, common_n, figures, extension="svg")


if __name__ == "__main__":
    main()
