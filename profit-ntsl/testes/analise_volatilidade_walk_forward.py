"""Compara previsões de variância walk-forward sem alterar o SQLite."""

import argparse
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from arch import arch_model

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from motores.motor_swing import _garch_parameters_are_interior

DB_PATH = BASE_DIR / "database" / "b3_quant_market.db"
MODEL_NAMES = ("rolling20", "rolling60", "EWMA94", "GARCH-normal")


def _read_market_data(min_adtv: float) -> Tuple[List[Tuple[str, float]], Dict[str, List[Tuple[str, float]]]]:
    uri = DB_PATH.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        candidates = conn.execute(
            """
            SELECT a.ticker, l.adtv
            FROM ativos AS a
            INNER JOIN liquidez AS l ON l.ticker = a.ticker
            WHERE a.is_ativo = 1 AND l.adtv >= ?
            ORDER BY l.adtv DESC, a.ticker
            """,
            (min_adtv,),
        ).fetchall()
        if not candidates:
            return [], {}

        tickers = [row[0] for row in candidates]
        placeholders = ",".join("?" for _ in tickers)
        bars = conn.execute(
            f"""
            SELECT ticker, timestamp, close
            FROM cotacoes_historicas
            WHERE timeframe = '1d' AND ticker IN ({placeholders})
            ORDER BY ticker, timestamp
            """,
            tickers,
        ).fetchall()

    history: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
    for ticker, timestamp, close in bars:
        try:
            price = float(close)
        except (TypeError, ValueError):
            continue
        if np.isfinite(price) and price > 0.0:
            history[ticker].append((str(timestamp), price))
    return [(row[0], float(row[1])) for row in candidates], history


def _contains_extreme_jump(prices: np.ndarray) -> bool:
    if len(prices) < 2:
        return False
    ratios = prices[1:] / prices[:-1]
    return bool(np.any((ratios > 1.8) | (ratios < 0.2)))


def _ewma_variance(history: np.ndarray, decay: float) -> float:
    seed_size = min(20, len(history))
    variance = float(np.var(history[:seed_size], ddof=1))
    for observed_return in history[seed_size:]:
        variance = decay * variance + (1.0 - decay) * float(observed_return ** 2)
    return variance


def _qlike(forecast_variance: float, realized_return: float) -> float:
    return float(np.log(forecast_variance) + realized_return ** 2 / forecast_variance)


def _fit_garch_variance(history: np.ndarray) -> Tuple[float, str]:
    fit = arch_model(
        history * 100.0,
        vol="Garch",
        p=1,
        q=1,
        mean="Zero",
        dist="normal",
        rescale=False,
    ).fit(disp="off", show_warning=False)
    if fit.convergence_flag != 0:
        return float("nan"), "nonconverged"

    alpha = float(fit.params.get("alpha[1]", np.nan))
    beta = float(fit.params.get("beta[1]", np.nan))
    if not _garch_parameters_are_interior(alpha, beta):
        return float("nan"), "boundary"

    variance_pct = float(fit.forecast(horizon=1, reindex=False).variance.values[-1, 0])
    variance = variance_pct / 10_000.0
    if not np.isfinite(variance) or variance <= 0.0:
        return float("nan"), "invalid_forecast"
    return variance, "valid"


def run_analysis(top_assets: int, min_adtv: float, train_days: int, oos_days: int) -> int:
    candidates, histories = _read_market_data(min_adtv)
    if train_days < 60 or oos_days < 3 or top_assets < 1:
        raise ValueError("Use train_days >= 60, oos_days >= 3 e top_assets >= 1.")

    selected = []
    skipped = Counter()
    required_bars = train_days + oos_days + 1
    for ticker, adtv in candidates:
        bars = histories.get(ticker, [])
        if len(bars) < required_bars:
            skipped["insufficient_history"] += 1
            continue
        prices = np.asarray([row[1] for row in bars], dtype=float)
        if _contains_extreme_jump(prices):
            skipped["extreme_price_jump"] += 1
            print(f"EXCLUÍDO {ticker}: salto de preço acima de 80%; revisar qualidade da série.")
            continue
        selected.append((ticker, adtv, bars))
        if len(selected) == top_assets:
            break

    print(
        f"Universo líquido: ADTV >= R$ {min_adtv:,.0f}; "
        f"selecionados={len(selected)} de até {len(candidates)} candidatos."
    )
    print(f"Exclusões antes do corte: {dict(skipped)}")
    if not selected:
        print(
            "Nenhum ativo atende ao histórico mínimo. "
            f"Necessários pelo menos {required_bars} fechamentos diários."
        )
        return 2

    all_records = []
    asset_records = {}
    rejected = Counter()
    errors = Counter()
    error_examples = []
    expected_forecasts = 0

    for ticker, adtv, bars in selected:
        dates = [row[0] for row in bars]
        prices = np.asarray([row[1] for row in bars], dtype=float)
        returns = np.diff(np.log(prices))
        return_dates = dates[1:]
        test_days = min(oos_days, len(returns) - train_days)
        first_target = len(returns) - test_days
        ticker_records = []

        for target in range(first_target, len(returns)):
            history = returns[target - train_days:target]
            row = {
                "ticker": ticker,
                "adtv": adtv,
                "date": return_dates[target],
                "target": target - first_target,
                "realized": float(returns[target]),
                "rolling20": float(np.var(history[-20:], ddof=1)),
                "rolling60": float(np.var(history[-60:], ddof=1)),
                "EWMA94": _ewma_variance(history, 0.94),
            }
            expected_forecasts += 1
            try:
                forecast, status = _fit_garch_variance(history)
                if status == "valid":
                    row["GARCH-normal"] = forecast
                else:
                    rejected[status] += 1
            except Exception as exc:
                errors[type(exc).__name__] += 1
                if len(error_examples) < 5:
                    error_examples.append(f"{ticker} {return_dates[target]}: {exc}")
            ticker_records.append(row)
            all_records.append(row)

        asset_records[ticker] = ticker_records

    valid_garch_rows = [row for row in all_records if "GARCH-normal" in row]
    valid_count = len(valid_garch_rows)
    print(
        f"Walk-forward: treino móvel={train_days} pregões, "
        f"fora da amostra até {oos_days} pregões por ativo."
    )
    print(f"Ativos avaliados: {len(selected)} | previsões alvo: {expected_forecasts}")
    print(
        f"GARCH válido: {valid_count}/{expected_forecasts} "
        f"({100.0 * valid_count / expected_forecasts:.1f}%) | "
        f"rejeitados={dict(rejected)} | erros={dict(errors)}"
    )
    for example in error_examples:
        print(f"ERRO DE AJUSTE: {example}")
    if valid_count == 0:
        print("Nenhuma previsão GARCH válida; comparação pareada indisponível.")
        return 0

    test_target_count = max(len(rows) for rows in asset_records.values())
    segment_size = max(1, int(np.ceil(test_target_count / 3)))
    segments = (
        ("antigo", 0, segment_size),
        ("intermediário", segment_size, 2 * segment_size),
        ("recente", 2 * segment_size, test_target_count),
    )
    print("\nQLIKE pareado nas mesmas previsões GARCH válidas (menor é melhor):")
    for label, start, end in segments:
        segment_rows = [
            row for row in valid_garch_rows if start <= row["target"] < end
        ]
        if not segment_rows:
            continue
        first_date = min(row["date"] for row in segment_rows)
        last_date = max(row["date"] for row in segment_rows)
        print(f"\n{label}: {first_date} a {last_date} | amostras ativo-dia={len(segment_rows)}")
        for model_name in MODEL_NAMES:
            score = float(np.mean([
                _qlike(row[model_name], row["realized"])
                for row in segment_rows
            ]))
            print(f"  {model_name:12s}: QLIKE={score:.4f}")

    print("\nQLIKE pareado por ativo, período completo:")
    for ticker, adtv, _bars in selected:
        matched = [row for row in asset_records[ticker] if "GARCH-normal" in row]
        if not matched:
            print(f"  {ticker:8s} ADTV=R$ {adtv:,.0f}: sem GARCH válido")
            continue
        scores = {
            model_name: float(np.mean([
                _qlike(row[model_name], row["realized"])
                for row in matched
            ]))
            for model_name in MODEL_NAMES
        }
        print(
            f"  {ticker:8s} ADTV=R$ {adtv:,.0f} n={len(matched):3d} "
            + " ".join(f"{name}={scores[name]:.3f}" for name in MODEL_NAMES)
        )

    print(
        "\nNota: estudo exploratório de volatilidade; previsões pareadas, "
        "universo selecionado por liquidez atual (há viés de sobrevivência), "
        "sem custos de estratégia e sem implicar sinal ou stop operacional."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Walk-forward de volatilidade para ações líquidas; SQLite somente leitura."
    )
    parser.add_argument("--top-assets", type=int, default=10)
    parser.add_argument("--min-adtv", type=float, default=50_000_000.0)
    parser.add_argument("--train-days", type=int, default=120)
    parser.add_argument("--oos-days", type=int, default=120)
    args = parser.parse_args()
    return run_analysis(
        top_assets=args.top_assets,
        min_adtv=args.min_adtv,
        train_days=args.train_days,
        oos_days=args.oos_days,
    )


if __name__ == "__main__":
    raise SystemExit(main())
