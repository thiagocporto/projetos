import os
import sys
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from consolidacao.consolidador_painel import _filtrar_top10
from motores.common.econometria_math import compute_asset_econometrics, compute_kalman_filter
from motores import motor_swing


class SwingTradeTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        prices = [30.0]
        for _ in range(120):
            prices.append(prices[-1] - 0.12 * (prices[-1] - 30.0) + rng.normal(0.0, 0.35))
        self.prices = np.asarray(prices)

    def run_with_database(self, current_prices=None):
        price_rows = [
            {
                "ticker": "AAA3",
                "timestamp": (date(2026, 1, 1) + timedelta(days=i)).isoformat(),
                "close": price,
            }
            for i, price in enumerate(self.prices)
        ]

        class Cursor:
            rows = []

            def execute(self, query):
                if "FROM ativos" in query:
                    self.rows = [{"ticker": "AAA3", "setor": "Teste"}]
                elif "FROM liquidez" in query:
                    self.rows = [{"ticker": "AAA3", "adtv": 20_000_000.0}]
                elif "FROM proventos" in query:
                    self.rows = [{
                        "ticker": "AAA3",
                        "dy_12m": 0.0,
                        "dy_24m": 0.0,
                        "div_12m_reais": 0.0,
                        "selo_dividendos": "Teste",
                    }]
                else:
                    self.rows = price_rows
                return self

            def fetchall(self):
                return self.rows

        class Connection:
            def cursor(self):
                return Cursor()

        class Session:
            def __enter__(self):
                return Connection()

            def __exit__(self, *_args):
                return False

        old_db_session = motor_swing.db_session
        try:
            motor_swing.db_session = Session
            return motor_swing.run_motor_swingtrade(current_prices)[0]
        finally:
            motor_swing.db_session = old_db_session

    def test_spot_price_does_not_change_historical_model_fit(self):
        historical = compute_asset_econometrics(self.prices, window_eq=21)
        current = 32.0
        with_spot = compute_asset_econometrics(
            self.prices,
            window_eq=21,
            current_price=current,
        )

        for index in (0, 1, 2, 3, 4, 5, 8, 9):
            self.assertAlmostEqual(historical[index], with_spot[index])
        self.assertEqual(with_spot[7], current)
        self.assertAlmostEqual(
            with_spot[6],
            (np.log(current) - np.log(with_spot[8])) / with_spot[4],
        )

    def test_kalman_uses_spot_without_rewriting_daily_returns(self):
        current = 32.0
        estimate, _, deviation = compute_kalman_filter(
            self.prices,
            current_price=current,
        )
        self.assertGreater(estimate, 0.0)
        self.assertEqual(deviation, round((current / estimate - 1.0) * 100.0, 2))

    def test_swing_motor_keeps_history_separate_from_current_quote(self):
        first = self.run_with_database({"AAA3": 31.0})
        second = self.run_with_database({"AAA3": 32.0})
        stale = self.run_with_database()

        self.assertEqual(first["LastPrice"], 31.0)
        self.assertEqual(second["LastPrice"], 32.0)
        self.assertEqual(first["FairPrice"], second["FairPrice"])
        self.assertEqual(first["FairPrice_Type"], second["FairPrice_Type"])
        self.assertEqual(first["SigmaEq"], second["SigmaEq"])
        self.assertNotEqual(first["ZScore"], second["ZScore"])
        self.assertTrue(first["Has_Current_Quote"])
        self.assertFalse(stale["Has_Current_Quote"])
        self.assertFalse(stale["Signal_Eligible"])
        self.assertLessEqual(stale["Score"], 49.0)

    def test_nonconverged_or_unavailable_models_are_not_confidence_scores(self):
        old_hmm, old_arch = motor_swing.HMM_AVAILABLE, motor_swing.ARCH_AVAILABLE
        try:
            motor_swing.HMM_AVAILABLE = False
            returns = np.concatenate((np.zeros(50), np.full(10, 0.01)))
            _, confidence, signal, method = motor_swing._compute_markov_regime(returns)
            self.assertEqual(method, "Fallback")
            self.assertEqual(confidence, 0.0)
            self.assertEqual(signal, "FAVORAVEL")

            motor_swing.ARCH_AVAILABLE = False
            _, _, stop, method = motor_swing._compute_garch11_vol(
                np.diff(np.log(self.prices)),
                current_price=32.0,
            )
            self.assertEqual(method, "Fallback GARCH fixo")
            self.assertLess(stop, 32.0)
        finally:
            motor_swing.HMM_AVAILABLE, motor_swing.ARCH_AVAILABLE = old_hmm, old_arch

    def test_garch_boundary_estimates_are_rejected(self):
        self.assertTrue(motor_swing._garch_parameters_are_interior(0.08, 0.88))
        self.assertFalse(motor_swing._garch_parameters_are_interior(0.0, 1.0))
        self.assertFalse(motor_swing._garch_parameters_are_interior(0.9965, 0.0035))
        self.assertFalse(motor_swing._garch_parameters_are_interior(float("nan"), 0.8))

        class FitResult:
            convergence_flag = 0
            params = {"alpha[1]": 0.0, "beta[1]": 1.0}

        class Model:
            def fit(self, **_kwargs):
                return FitResult()

        with patch.object(motor_swing, "ARCH_AVAILABLE", True), patch.object(
            motor_swing, "arch_model", return_value=Model(), create=True
        ):
            *_, method = motor_swing._compute_garch11_vol(
                np.diff(np.log(self.prices)),
                current_price=32.0,
            )
        self.assertEqual(method, "Fallback GARCH fixo")

    def test_swing_stop_is_never_marked_operational(self):
        with patch.object(
            motor_swing,
            "_compute_markov_regime",
            return_value=("Lateral (Fallback)", 0.0, "NEUTRO", "Fallback"),
        ), patch.object(
            motor_swing,
            "_compute_garch11_vol",
            return_value=(5.4, 12.07, 11.45, "Fallback GARCH fixo"),
        ):
            fallback_row = self.run_with_database({"AAA3": 31.0})

        self.assertFalse(fallback_row["StopPrice_Operational"])
        self.assertEqual(fallback_row["StopPrice_Status"], "FALLBACK_REFERENCE_ONLY")
        self.assertIn("sem stop operacional", fallback_row["Pilar_Valor_4"])
        self.assertNotIn("Stop R$", fallback_row["Sintese_Pilares"])

        with patch.object(
            motor_swing,
            "_compute_markov_regime",
            return_value=("Lateral (Fallback)", 0.0, "NEUTRO", "Fallback"),
        ), patch.object(
            motor_swing,
            "_compute_garch11_vol",
            return_value=(2.0, 4.0, 29.0, "GARCH(1,1) MLE"),
        ):
            model_row = self.run_with_database({"AAA3": 31.0})

        self.assertFalse(model_row["StopPrice_Operational"])
        self.assertEqual(model_row["StopPrice_Status"], "ESTIMATE_NOT_VALIDATED")
        self.assertIn("sem validação operacional", model_row["Pilar_Valor_4"])

    def test_extreme_historical_jumps_are_flagged(self):
        self.assertTrue(motor_swing._has_unadjusted_price_jump(np.array([10.0, 20.0])))
        self.assertTrue(motor_swing._has_unadjusted_price_jump(np.array([10.0, 1.0])))
        self.assertFalse(motor_swing._has_unadjusted_price_jump(np.array([10.0, 10.5])))

    def test_swing_top10_requires_explicit_signal_eligibility(self):
        base = {
            "Is_Liquido": True,
            "Score": 60.0,
            "LastPrice": 90.0,
            "FairPrice": 100.0,
        }
        rows = [
            {**base, "Ticker": "AAA3", "Signal_Eligible": True},
            {**base, "Ticker": "BBB3", "Signal_Eligible": False},
        ]
        selected = _filtrar_top10(rows, horizonte="swingtrade")
        self.assertEqual([row["Ticker"] for row in selected], ["AAA3"])


if __name__ == "__main__":
    unittest.main()
