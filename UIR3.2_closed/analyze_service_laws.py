"""Проверка п. 3.4 и сравнение трёх законов с экспоненциальной базой."""
import csv
from math import isclose, isfinite, sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LAWS = {0: "Экспоненциальный", 1: "Эрланг-2", 2: "Гиперэкспоненциальный"}
POPULATIONS = range(1, 11)
CYCLES = 5000


def rows(filename):
    with (ROOT / filename).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source, delimiter=";"):
            yield {key: float(value) for key, value in row.items()}


def verified_runs():
    runs = {}
    for line, r in enumerate(rows("results_3_4.csv"), start=2):
        m, law = r["M"], r["lawU2"]
        if r["cycleLimit"] != CYCLES:
            continue
        if not (all(map(isfinite, r.values())) and m in POPULATIONS and law in LAWS
                and m == r["inNetwork"] and r["completedCycles"] == CYCLES
                and r["b1_s"] == 5 and r["c1"] == 1 and r["duration_s"] > 0
                and r["nServiceU2"] >= 2 and r["nServiceU2"].is_integer()
                and r["meanServiceU2_s"] > 0 and r["cvServiceU2"] >= 0):
            raise ValueError(f"Строка {line}: проверьте параметры и счётчики")
        queues = [r[f"Lq{i}"] for i in range(1, 5)]
        utils = [r[f"u{i}"] for i in range(1, 5)]
        busy = sum(u * c for u, c in zip(utils, (1, 1, 1, 4)))
        x = CYCLES / r["duration_s"]
        if not (all(0 <= u <= 1 for u in utils) and min(queues) >= 0
                and isclose(sum(queues) + busy, m)
                and isclose(x, r["throughput_per_s"])
                and isclose(sum(queues) / x, r["wait_per_cycle_s"])
                and isclose(m / x, r["stay_per_cycle_s"])
                and (m != 1 or isclose(sum(queues), 0, abs_tol=1e-12))):
            raise ValueError(f"Строка {line}: не сходятся балансы, X, W или T")
        key = int(law), int(m)
        if key in runs and r != runs[key]:
            raise ValueError(f"Разные прогоны для {key}: разделите серии по seed")
        runs[key] = r

    missing = [(law, m) for law in LAWS for m in POPULATIONS if (law, m) not in runs]
    if missing:
        raise ValueError(f"Пропущены пары (lawU2, M): {missing}")
    # Сопоставляем все общие поля контрольных конфигураций.
    control = runs[0, 6]
    baselines = [r for r in rows("results_3_2.csv") if r["M"] == 6 and
                 r["b1_s"] == 5 and r["c1"] == 1 and r["completedCycles"] == CYCLES]
    if not baselines or not all(all(isclose(control[k], v) for k, v in r.items())
                                for r in baselines):
        raise ValueError("Контроль M=6 расходится с базовым прогоном п. 3.2")
    checked = set()
    for r in rows("results.csv"):
        if r["cycleLimit"] == CYCLES and r["M"] in POPULATIONS:
            base = runs[0, r["M"]]
            if not all(isclose(base[k], r[k]) for k in base.keys() & r.keys()):
                raise ValueError(f"Расхождение с п. 3.1 при M={r['M']}")
            checked.add(r["M"])
    if checked != set(POPULATIONS):
        raise ValueError("Неполная экспоненциальная контрольная серия п. 3.1")
    return runs


def write_comparison(runs):
    output = ROOT / "comparison_3_4.csv"
    fields = ["throughput_per_s", "wait_per_cycle_s", "stay_per_cycle_s", "Lq2"]
    with output.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(["M", "Закон У2", *fields, "u2_pct", "meanServiceU2_s",
                         "cvServiceU2", "delta_X_pct", "delta_W_pct", "delta_T_pct",
                         "delta_Lq2_pct"])
        for m in POPULATIONS:
            for law, name in LAWS.items():
                r, base = runs[law, m], runs[0, m]
                # При M=1 базовые W и Lq2 равны нулю: относительное изменение не определено.
                changes = [100 * (r[k] / base[k] - 1) if base[k] else "" for k in fields]
                writer.writerow([m, name, *(r[k] for k in fields), 100 * r["u2"],
                                 r["meanServiceU2_s"], r["cvServiceU2"], *changes])
    return output


if __name__ == "__main__":
    runs = verified_runs()
    print(f"Проверено {len(runs)} сценариев, контроль п. 3.2 и серия п. 3.1 совпали.")
    for law, target in zip(LAWS, [1, 1 / sqrt(2), 2]):
        series = [runs[law, m] for m in POPULATIONS]
        means = [r["meanServiceU2_s"] for r in series]
        cvs = [r["cvServiceU2"] for r in series]
        print(f"{LAWS[law]}: средние {min(means):.3f}…{max(means):.3f} с; "
              f"КВ {min(cvs):.3f}…{max(cvs):.3f} (теория {target:.3f})")
    print(write_comparison(runs))
