"""Из каталога проекта: python3 UIR3.1/build_report_data.py (нужен matplotlib)."""
import json
from math import isclose, sqrt
from statistics import correlation, mean, stdev

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

from plot_results import COLORS, FLOWS, LOADS, ROOT, draw, first_stable, read_measurements, read_runs
from prepare_control_study import CONTROL_PLAN, PLAN, SAMPLE_PLAN, SEED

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


def read_control_study():
    runs = {}
    for r in read_measurements(ROOT / "control_study_results.csv"):
        key = int(r["flowType"]), round(r["rhoNom"], 2), int(r["arrived"])
        if key in runs or r["seed"] != SEED:
            raise ValueError(f"Дублирование сценария или неверный seed: {key}")
        runs[key] = r
    if set(runs) != set(PLAN):
        raise ValueError("Сохранённые прогоны не соответствуют плану контрольного исследования")
    return runs


def control_tables(runs):
    tables = []
    deltas = []
    for number, key in enumerate(CONTROL_PLAN, start=14):
        mode, _, n = key
        r = runs[key]
        if not (r["servers"] == 1 and r["queueCapacity"] == r["served"] == n and
                r["lost"] == 0 and r["meanGap_s"] == 20 and r["meanService_s"] == 10):
            raise ValueError(f"Некорректный одноприборный контроль: {key}")
        b, a = r["meanService_s"], r["meanGap_s"]
        cv = 1 if mode == 4 else 0
        rho = b / a
        wait = rho * b * (1 + cv ** 2) / (2 * (1 - rho))
        ref = [rho, 1 / a, wait, wait + b]
        obs = [r[key] for key in ("utilization", "throughput_per_s", "waitMean_s", "stayMean_s")]
        delta = [100 * (y / x - 1) for x, y in zip(ref, obs)]
        deltas.extend(delta)
        tables.append(dict(name="M/M/1" if mode == 4 else "M/D/1",
                           params=parameters(number, r, "П", str(cv)),
                           reference=[fmt(x, p) for x, p in zip(ref, (4, 5, 3, 3))],
                           observed=[fmt(x, p) for x, p in zip(obs, (4, 5, 3, 3))],
                           delta=[fmt(value, 2) for value in delta]))
    return tables, fmt(max(map(abs, deltas)), 2)


def variability_comparison():
    rows = []
    for rho in (0.50, 0.95):
        mean_service = 20 * rho
        exponential = mean_service * rho / (1 - rho)
        # Корень E3/M/1 строго меньше корня M/M/1, равного ρ.
        left, right = 0.0, rho
        for _ in range(60):
            root = (left + right) / 2
            if (1 + (1 - root) / (3 * rho)) ** -3 > root:
                left = root
            else:
                right = root
        root = (left + right) / 2
        erlang_arrivals = mean_service * root / (1 - root)
        erlang_service = exponential * (1 + 1 / 3) / 2
        rows.append([fmt(rho, 2), fmt(exponential, 2), fmt(erlang_arrivals, 2),
                     fmt(erlang_service, 2), fmt(100 * (1 - erlang_arrivals / exponential), 1),
                     fmt(100 * (1 - erlang_service / exponential), 1)])
    return rows


def structure_comparison(capacity_runs):
    queue_change, server_rows = [], []
    waiting_places = 2
    mean_service = 20
    for rho, runs in capacity_runs.items():
        before, after = runs[waiting_places], runs[20]
        queue_change.append(dict(
            rho=fmt(rho, 2), loss_pp=fmt(100 * (before["lossProbability"] - after["lossProbability"]), 2),
            wait_pct=fmt(100 * (after["waitMean_s"] / before["waitMean_s"] - 1), 0),
            stay_pct=fmt(100 * (after["stayMean_s"] / before["stayMean_s"] - 1), 0)))

        for servers in (1, 2, 3):
            offered = servers * rho
            weights = [1.0]
            for n in range(1, servers + waiting_places + 1):
                weights.append(weights[-1] * offered / min(n, servers))
            total = sum(weights)
            loss = weights[-1] / total
            mean_queue = sum(i * p for i, p in enumerate(weights[servers:])) / total
            admitted_rate = (offered / mean_service) * (1 - loss)
            wait = mean_queue / admitted_rate
            server_rows.append([fmt(rho, 2), str(servers), fmt(100 * loss, 2),
                                fmt(wait, 2), fmt(wait + mean_service, 2)])
    return dict(queue=queue_change, servers=server_rows)


def cdf_distance(sample, cdf):
    """Максимальное отклонение от эмпирической функции с обеих сторон скачков."""
    counts = np.arange(1, sample.size + 1)
    fitted = cdf(np.sort(sample))
    return max(np.max(counts / sample.size - fitted), np.max(fitted - (counts - 1) / sample.size))


def time_distributions(runs, original):
    data = np.loadtxt(ROOT / "individual_times.csv.gz", delimiter=";", skiprows=1)
    distributions = {}
    rows = []
    zero_shares, positive_cvs, wait_distances, stay_exp, stay_h2 = [], [], [], [], []
    for flow, rho, n in SAMPLE_PLAN:
        run = runs[flow, rho, n]
        reference = original[flow, rho][n]
        wait, stay = data[(data[:, 0] == flow) & (data[:, 1] == rho), 2:].T
        if not (run["servers"] == 2 and run["queueCapacity"] == 2 and wait.size == run["served"]
                and np.isfinite(wait).all() and np.isfinite(stay).all()
                and np.all(wait >= 0) and np.all(stay >= wait)
                and all(isclose(run[k], v, rel_tol=1e-10, abs_tol=1e-12)
                        for k, v in reference.items())):
            raise ValueError(f"Не совпадают данные сценария {flow}, ρ={rho}")
        for values, metric in ((wait, "wait"), (stay, "stay")):
            if not (isclose(values.mean(), run[f"{metric}Mean_s"], rel_tol=1e-10)
                    and isclose(values.std(ddof=1), run[f"{metric}SD_s"], rel_tol=1e-10)):
                raise ValueError(f"Не совпадают моменты {metric} для {flow}, ρ={rho}")
        positive = wait[wait > 0]
        zero_shares.append(100 * (wait.size - positive.size) / wait.size)
        positive_cvs.append(positive.std(ddof=1) / positive.mean())
        wait_distances.append(cdf_distance(positive, lambda t: -np.expm1(-t / positive.mean())))
        b = stay.mean()
        cv = stay.std(ddof=1) / b
        # H2 с равными вкладами ветвей в среднее, подгонка по среднему и КВ.
        p = (1 + sqrt((cv ** 2 - 1) / (cv ** 2 + 1))) / 2
        stay_exp.append(cdf_distance(stay, lambda t: -np.expm1(-t / b)))
        stay_h2.append(cdf_distance(stay, lambda t: 1 - p * np.exp(-2 * p * t / b)
                                   - (1 - p) * np.exp(-2 * (1 - p) * t / b)))
        distributions[flow, rho] = positive, stay
        rows.append([NAMES[flow], fmt(rho, 2), fmt(wait.size, 0), fmt(zero_shares[-1], 1),
                     fmt(wait.std(ddof=1) / wait.mean(), 2), fmt(positive_cvs[-1], 2), fmt(cv, 2)])
    if data.shape[0] != sum(runs[key]["served"] for key in SAMPLE_PLAN):
        raise ValueError("CSV индивидуальных времён содержит лишние строки")

    def span(values, digits, scale=1):
        return f"{fmt(scale * min(values), digits)}–{fmt(scale * max(values), digits)}"

    return distributions, dict(rows=rows, count=fmt(len(data), 0), zero=span(zero_shares, 1),
                               positive_cv=span(positive_cvs, 2),
                               wait_distance=span(wait_distances, 1, 100),
                               stay_exp=span(stay_exp, 1, 100),
                               stay_h2=span(stay_h2, 1, 100),
                               h2_better=sum(1 for h2, ex in zip(stay_h2, stay_exp) if h2 < ex))


def plot_time_distributions(distributions, output):
    fig, grid = plt.subplots(3, 2, figsize=(7.8, 6), sharex="col", sharey=True,
                             layout="constrained")
    for flow, axes in zip(FLOWS, grid):
        for index, (ax, limit) in enumerate(zip(axes, (3500, 8000))):
            edges = np.linspace(0, limit, 29 if index == 0 else 33)
            for rho, color, line in zip(LOADS, COLORS, ("-", "--", "-.", ":")):
                values = distributions[flow, rho][index]
                counts, _ = np.histogram(values, bins=edges)
                ax.stairs(100 * counts / values.size, edges, color=color, linestyle=line,
                          linewidth=1.6, label=fmt(rho, 2))
            ax.set(xlim=(0, limit), ylim=(0, None))
            ax.grid(axis="y", alpha=0.25)
            ax.spines[["top", "right"]].set_visible(False)
        axes[0].set_ylabel(f"{FLOWS[flow]}\nДоля в интервале, %")
    grid[0, 0].set_title("Положительное ожидание", loc="left")
    grid[0, 1].set_title("Время пребывания", loc="left")
    grid[-1, 0].set_xlabel("Время, с")
    grid[-1, 1].set_xlabel("Время, с")
    grid[0, 1].legend(title="Номинальная нагрузка", ncol=2, frameon=False, loc="upper right")
    fig.savefig(output, metadata={"Date": None})
    plt.close(fig)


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


def read_capacity_runs():
    series = {0.50: {}, 0.90: {}}
    for run in read_measurements(ROOT / "queue_capacity_results.csv"):
        rho = round(run["rhoNom"], 2)
        capacity = int(run["queueCapacity"])
        if (rho not in series or run["flowType"] != 3 or run["servers"] != 2 or
                capacity in series[rho]):
            raise ValueError(f"Некорректный вариант опыта с ёмкостью: ρ={rho}, E={capacity}")
        series[rho][capacity] = run
    settings = {(r["arrived"], r["meanGap_s"], r["seed"])
                for runs in series.values() for r in runs.values()}
    if len(settings) != 1 or any(not runs for runs in series.values()):
        raise ValueError("Для опыта с ёмкостью нужны обе нагрузки и одинаковые N, интервал и seed")
    return series


def capacity_table(series):
    loads = []
    for number, (rho, runs) in enumerate(series.items(), start=16):
        minimum = min(capacity for capacity, run in runs.items() if run["lost"] == 0)
        if not set(range(minimum + 1)).issubset(runs):
            raise ValueError(f"Для нагрузки {rho} проверены не все ёмкости до первого нуля")
        rows = []
        for capacity in sorted({0, 2, minimum - 1, minimum} & runs.keys()):
            run = runs[capacity]
            rows.append(dict(size=fmt(capacity, 0), lost=fmt(run["lost"], 0),
                             loss=fmt(100 * run["lossProbability"], 4),
                             wait=fmt(run["waitMean_s"], 2), stay=fmt(run["stayMean_s"], 2)))
        loads.append(dict(rho=fmt(rho, 2), mean_service=fmt(runs[0]["meanService_s"], 2),
                          minimum=fmt(minimum, 0), rows=rows,
                          params=parameters(number, runs[minimum], "П", "2,1 / 1")))
    run = series[0.50][0]
    return dict(arrivals=fmt(run["arrived"], 0), mean_gap=fmt(run["meanGap_s"], 2),
                seed=fmt(run["seed"], 0), count=fmt(sum(map(len, series.values())), 0),
                loads=loads)


def plot_capacity(series, output):
    fig, axes = plt.subplots(2, 2, figsize=(7.6, 4.45), sharex="col", layout="constrained")
    for (rho, runs), (loss, times) in zip(series.items(), axes.T):
        sizes = sorted(runs)
        minimum = min(size for size in sizes if runs[size]["lost"] == 0)
        loss.plot(sizes, [100 * runs[size]["lossProbability"] for size in sizes],
                  color=COLORS[0], linewidth=1.6)
        loss.set(title=f"Номинальная нагрузка {fmt(rho, 2)}", ylabel="Доля потерь, %")
        loss.annotate(f"E = {minimum}", (minimum, 0), xytext=(-4, 10),
                      textcoords="offset points", ha="right", fontsize=9)
        times.plot(sizes, [runs[size]["waitMean_s"] for size in sizes],
                   color=COLORS[0], linewidth=1.6, label="Ожидание")
        times.plot(sizes, [runs[size]["stayMean_s"] for size in sizes],
                   color=COLORS[1], linewidth=1.6, linestyle="--", label="Пребывание")
        times.set(xlabel="Мест в очереди", ylabel="Среднее время, с")
        times.legend(loc="lower right", bbox_to_anchor=(0.92, 0), frameon=False, fontsize=9)
        for ax in (loss, times):
            ax.axvline(minimum, color="#64748b", linestyle=":", linewidth=1.1)
            ax.set_ylim(bottom=0)
            ax.grid(axis="y", alpha=0.25)
            ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(output, metadata={"Date": None})
    plt.close(fig)


def main():
    measurements = list(read_measurements())
    series = read_runs(measurements)
    capacity_runs = read_capacity_runs()
    control_runs = read_control_study()
    controls, control_deviation = control_tables(control_runs)
    distributions, distribution_data = time_distributions(control_runs, series)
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
                border=border, baseline=baseline_tables(), controls=controls,
                control_deviation=control_deviation, distributions=distribution_data,
                trace=trace_stats, queue_capacity=capacity_table(capacity_runs),
                variability=variability_comparison(), structure=structure_comparison(capacity_runs))
    (REPORT / "tables.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")
    figures = REPORT / "figures"
    figures.mkdir(exist_ok=True)
    with matplotlib.rc_context({"svg.hashsalt": "uir31-report"}):
        plot_transition(series, figures / "transition.svg")
        plot_capacity(capacity_runs, figures / "queue_capacity.svg")
        plot_time_distributions(distributions, figures / "time_distributions.svg")
        for flow in FLOWS:
            draw(series, common_n, figures, flow=flow, extension="svg")
        draw(series, common_n, figures, extension="svg")


if __name__ == "__main__":
    main()
