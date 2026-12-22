"""Обновить таблицы и гистограммы отчёта из сохранённых результатов AnyLogic."""
import csv
import json
from math import factorial, isclose
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
REPORT = ROOT.parent / "UIR3.2_closed" / "report"
LAWS = ("Экспоненциальное", "Эрланг‑2", "Гиперэксп.")
FLOWS = {-1: "ЗСеМО", 0: "Прост.", 1: "Детерм."}
SCOPES = ("Сеть", "У1", "У2", "У3", "У4")
COLORS = ("#284e72", "#a7481e", "#277861")


def read_runs():
    runs = {}
    for closed in (0, 1):
        mode = "closed" if closed else "open"
        with (ROOT / f"results_3_5_{mode}.csv").open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file, delimiter=";"):
                key = (closed, int(row["lawU2"]), -1 if closed else int(row["inputType"]),
                       0.0 if closed else float(row["lambda_per_s"]))
                if key in runs:
                    raise ValueError(f"Дублированный сценарий {key}")
                runs[key] = {field: float(value) for field, value in row.items()}
    return runs


def distance(sample, fitted):
    n = sample.size
    before = np.arange(n) / n
    after = before + 1 / n
    return float(max(np.max(after - fitted), np.max(fitted - before)))


def approximate(sample):
    """Расстояние по CDF условной положительной части. Нули учтены отдельно."""
    positive = np.sort(sample[sample > 0])
    if len(positive) == 0:
        return "Точка в нуле", None
    scale = positive.mean()
    cv = positive.std(ddof=1) / scale
    x = positive / scale
    fits = {"Эксп.": distance(positive, -np.expm1(-x))}
    if cv < 1:
        k = max(2, min(12, round(1 / cv**2))) if cv else 12
        z = k * x
        cdf = 1 - np.exp(-z) * sum(z**i / factorial(i) for i in range(k))
        fits[f"Эрланг-{k}"] = distance(positive, cdf)
    elif cv > 1:
        p = (1 + np.sqrt((cv * cv - 1) / (cv * cv + 1))) / 2
        cdf = 1 - p * np.exp(-2 * p * x) - (1 - p) * np.exp(-2 * (1 - p) * x)
        fits["Гиперэксп."] = distance(positive, cdf)
    best = min(fits, key=fits.get)
    return best, fits[best]


def describe(samples):
    entries = []
    for metric in samples.T:
        avg = float(metric.mean())
        cv = float(metric.std(ddof=1) / avg) if avg > 0 else None
        fit, diff = approximate(metric)
        entries.append(dict(mean=avg, cv=cv, zero=float(np.mean(metric == 0)),
                            fit=fit, max_cdf_error=diff))
    return entries


def load_samples(runs):
    data = np.loadtxt(ROOT / "individual_3_5.csv.gz", delimiter=";", skiprows=1)
    if not np.isfinite(data).all() or np.any(data[:, 5] < 0) or np.any(data[:, 6] < data[:, 5]):
        raise ValueError("Некорректные времена ожидания и пребывания")
    samples, stats = {}, {}
    for key, run in runs.items():
        rows = data[(data[:, :4] == key).all(axis=1), 4:]
        for scope in range(5):
            values = rows[rows[:, 0] == scope, 1:] / 1000
            if len(values) < 2:
                raise ValueError(f"Нет времен для {key}, {SCOPES[scope]}")
            samples[key, scope] = values
            stats[key, scope] = describe(values)
        network = samples[key, 0]
        if key[0]:
            if len(network) != run["completed"]:
                raise ValueError("Число записанных циклов отличается от числа завершённых")
        elif len(network) > run["departures"]:
            raise ValueError("Число записанных заявок превышает число выходов")
        for i in range(1, 4):
            expected = np.sqrt((1 - run[f"u{i}"]) / run[f"u{i}"])
            if not isclose(expected, run[f"cvBusy{i}"], rel_tol=1e-8):
                raise ValueError("КВ занятости одноприборного узла не сошёлся")
    if len(data) != sum(map(len, samples.values())):
        raise ValueError("Есть индивидуальные времена без соответствующего прогона")
    return samples, stats


def fmt(value, digits=2):
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")


def results_3_3():
    with (ROOT / "results_3_3.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    return [[fmt(float(r["lambda_per_s"]), 6), fmt(100 * float(r["u1"])),
             fmt(float(r["throughput_per_s"]), 5),
             fmt(float(r["wait_s"])) if r["wait_s"] else "—",
             fmt(float(r["stay_s"])) if r["stay_s"] else "—"]
            for r in sorted(rows, key=lambda row: float(row["lambda_per_s"]))]


def histogram(samples, reference):
    keys = [(1, 2, -1, 0.0), (0, 2, 0, reference), (0, 2, 1, reference)]
    labels = ("Замкнутая, M = 5", "Разомкнутая, простейший", "Разомкнутая, детерминированный")
    fig, grid = plt.subplots(3, 2, figsize=(7.8, 5.9), layout="constrained")
    for axes, scope in zip(grid, (0, 1, 2)):
        for metric, ax in enumerate(axes):
            values = [samples[k, scope][:, metric] for k in keys]
            if metric == 0:
                values = [x[x > 0] for x in values]
            limit = np.ceil(max(np.quantile(x, .99) for x in values) / 5) * 5
            edges = np.linspace(0, limit, 25)
            for x, label, color, line in zip(values, labels, COLORS, ("-", "--", "-.")):
                counts, _ = np.histogram(x, edges)
                ax.stairs(100 * counts / x.size, edges, label=label, color=color, linestyle=line, lw=1.5)
            ax.set(xlim=(0, limit), ylim=(0, None))
            ax.grid(axis="y", alpha=.23)
            ax.spines[["top", "right"]].set_visible(False)
        axes[0].set_ylabel(f"{SCOPES[scope]}\nДоля в интервале, %")
    grid[0, 0].set_title("Положительное ожидание", loc="left")
    grid[0, 1].set_title("Пребывание", loc="left")
    grid[0, 1].legend(frameon=False, loc="upper right", fontsize=8)
    for ax in grid[-1]:
        ax.set_xlabel("Время, с")
    output = REPORT / "figures" / "histograms_3_5.svg"
    with matplotlib.rc_context({"svg.hashsalt": "uir32-histograms-35"}):
        fig.savefig(output, metadata={"Date":None})
    output.write_text("".join(line.rstrip(" \t")+"\n" for line in output.read_text().splitlines()),
                      encoding="utf-8")
    plt.close(fig)


def write_statistics(samples, stats):
    with (ROOT / "times_statistics_3_5.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, delimiter=";", lineterminator="\n")
        writer.writerow(["closed", "lawU2", "inputType", "lambda_per_s", "scope", "n"]
                        + [f"{kind}_{field}" for kind in ("wait", "stay")
                           for field in ("mean_s", "CV", "pZero", "positiveFit", "maxCDFerror")])
        for (key, scope), pair in stats.items():
            writer.writerow([*key, scope, len(samples[key, scope])]
                            + [value for metric in pair for value in metric.values()])


def main():
    runs = read_runs()
    samples, stats = load_samples(runs)
    write_statistics(samples, stats)
    reference = next(k[-1] for k in runs if k[:3] == (0, 2, 0))
    erlang = next(k[-1] for k in runs if k[:3] == (0, 1, 1))
    exp_keys = [(0, law, 0, reference) for law in range(3)]

    def network(key):
        w, t = stats[key, 0]
        return [fmt(w["mean"]), fmt(t["mean"]), fmt(w["cv"]), fmt(t["cv"])]

    def workload(key, node):
        r = runs[key]
        return [fmt(100 * r[f"u{node}"]), fmt(r[f"cvBusy{node}"], 3)]

    def node_times(key, node):
        w, t = stats[key, node]
        return [fmt(w["mean"]), fmt(t["mean"]), fmt(w["cv"]), fmt(t["cv"])]

    pairs, paired_nodes = [], []
    for law, rate in ((1, erlang), (2, reference)):
        for key in ((1, law, -1, 0.0), (0, law, 0, rate), (0, law, 1, rate)):
            pairs.append([LAWS[law], FLOWS[key[2]], fmt(rate, 6),
                          fmt(runs[key]["throughput_per_s"], 5), *network(key)])
            if key[2] != 1:
                paired_nodes.append([LAWS[law], FLOWS[key[2]],
                                     workload(key, 1)[0], node_times(key, 1)[0],
                                     workload(key, 2)[0], node_times(key, 2)[0]])
    common = [[LAWS[key[1]], *network(key)[:2], *node_times(key, 2)] for key in exp_keys]
    paired_input = []
    for law, rate in ((1, erlang), (2, reference)):
        for flow in (0, 1):
            key = (0, law, flow, rate)
            paired_input.append([LAWS[law], FLOWS[flow],
                                 *workload(key, 1), *workload(key, 2), *node_times(key, 2)])
    closed = [[LAWS[law], *network((1, law, -1, 0.0))] for law in range(3)]
    fits = []
    def short_fit(name):
        labels = {"Эксп.": "Э", "Гиперэксп.": "ГЭ"}
        return labels.get(name, name.replace("Эрланг-", "Эрл.‑"))

    for scope in range(5):
        row = [SCOPES[scope]]
        for k in ((1, 2, -1, 0.0), (0, 2, 0, reference), (0, 2, 1, reference)):
            w, t = stats[k, scope]
            row.extend((fmt(100 * w["zero"], 1), short_fit(w["fit"]), short_fit(t["fit"])))
        fits.append(row)

    observations = f"{sum(map(len, samples.values())):,}".replace(",", " ")
    data = dict(p33=results_3_3(), pairs=pairs, paired_nodes=paired_nodes, common=common,
                paired_input=paired_input, closed=closed, fits=fits, count=observations,
                reference=fmt(reference, 8),
                source_code="inputType == 1 ? 1.0 / lambdaIn : exponential(lambdaIn)")
    (REPORT / "tables_3_5.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                                           encoding="utf-8")
    histogram(samples, reference)


if __name__ == "__main__":
    main()
