"""Парные режимы: измерения ЗСеМО и расчёт РСеМО при λ = X, без имитации РСеМО."""
import csv
from math import factorial
from pathlib import Path

from analyze_service_laws import LAWS, POPULATIONS, verified_runs

VISITS = (2, .5, .5, 1)
SERVERS = (1, 1, 1, 4)
SERVICE = (5, 8.5, 5, 15)
OUTPUT = Path(__file__).with_name("comparison_networks.csv")


def node_waits(rate):
    """Стационарное среднее ожидание за посещение каждого узла M/M/c."""
    if rate <= 0:
        raise ValueError("Интенсивность должна быть положительной")
    waits = []
    for v, b, c in zip(VISITS, SERVICE, SERVERS):
        a = rate * v * b
        rho = a / c
        if rho >= 1:
            raise ValueError("Для стационарного расчёта нужна загрузка каждого узла < 1")
        # Последний член нормировки M/M/c включает все состояния с занятыми приборами.
        tail = a**c / (factorial(c) * (1-rho))
        prob_wait = tail / (sum(a**k / factorial(k) for k in range(c)) + tail)
        waits.append(prob_wait * b / (c-a))
    return waits


def open_exponential(rate):
    waits = node_waits(rate)
    wait = sum(v*t for v, t in zip(VISITS, waits))
    stay = wait + sum(v*b for v, b in zip(VISITS, SERVICE))
    return wait, stay


def compare(runs):
    pairs = []
    for law in LAWS:
        for m in POPULATIONS:
            r = runs[law, m]
            rate = r["throughput_per_s"]
            util = [rate*v*b/c for v, b, c in zip(VISITS, SERVICE, SERVERS)]
            stable_load = max(util) < 1
            exact = law == 0 and stable_load
            wait, stay = open_exponential(rate) if exact else (None, None)
            row = dict(lawU2=law, M=m, lambda_per_s=rate, closed_X_per_s=rate,
                       closed_W_s=r["wait_per_cycle_s"], closed_T_s=r["stay_per_cycle_s"],
                       load_below_capacity=stable_load,
                       open_X_balance_per_s=rate if stable_load else None,
                       open_W_Jackson_s=wait, open_T_Jackson_s=stay,
                       open_mean_population=rate*stay if exact else None)
            for i, u in enumerate(util, 1):
                row[f"closed_u{i}"] = r[f"u{i}"]
                row[f"open_offered_load{i}"] = u
            pairs.append(row)
    return pairs


def write_pairs(pairs):
    with OUTPUT.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(pairs[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(pairs)


if __name__ == "__main__":
    write_pairs(compare(verified_runs()))
