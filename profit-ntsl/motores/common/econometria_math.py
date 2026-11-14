"""
Núcleo Matemático e Econométrico Comum — B3 Quant.
Implementa o motor estatístico unificado para todos os horizontes:
1. Regressão AR(1) / Ornstein-Uhlenbeck em nível com teste ADF exato.
2. Variância estacionária exata: sigma_eq = sigma_epsilon / sqrt(1 - phi^2).
3. Detecção explícita de Não-Estacionariedade (Passeio Aleatório / Tendência pura).
4. Régua de Termômetro Institucional e aconselhamento unificado.
5. Filtro de Kalman Ótimo em Log-Preço acelerado via Numba JIT.
6. Hurst com proteção contra bid-ask bounce intradiário.
"""

import numpy as np
import pandas as pd
import warnings
from typing import Optional
warnings.filterwarnings("ignore")

try:
    from statsmodels.tsa.stattools import adfuller
    STATSMODELS_AVAILABLE = True
except Exception:
    STATSMODELS_AVAILABLE = False

try:
    from numba import njit
    NUMBA_AVAILABLE = True
except ImportError:
    NUMBA_AVAILABLE = False
    def njit(*args, **kwargs):
        def decorator(func):
            return func
        return decorator


def compute_asset_econometrics(
    prices_arr: np.ndarray,
    window_eq: int = 24,
    current_price: Optional[float] = None,
    adf_significance_level: Optional[float] = None,
):
    """
    Modelagem Econométrica Ornstein-Uhlenbeck / AR(1) Estrutural em Nível.
    Ajusta parâmetros e ADF apenas em prices_arr; current_price só atualiza o Z-Score.
    Quando definido, adf_significance_level seleciona o valor crítico tabulado do ADF.
    Retorna:
    (adf_tstat, gamma_hat, theta_ou, half_life, sigma_eq, vol_barra, z_last, last_p, mu_reais, is_estacionario)
    """
    prices_arr = np.asarray(prices_arr, dtype=float)
    prices_arr = prices_arr[np.isfinite(prices_arr) & (prices_arr > 0)]
    if current_price is not None and (
        not np.isfinite(current_price) or current_price <= 0.0
    ):
        raise ValueError("current_price deve ser finito e positivo.")
    if adf_significance_level is not None and (
        not np.isfinite(adf_significance_level)
        or adf_significance_level not in (0.01, 0.05, 0.10)
    ):
        raise ValueError("adf_significance_level deve ser 0.01, 0.05 ou 0.10.")
    observed_price = float(current_price) if current_price is not None else None
    if len(prices_arr) < 15:
        p_fallback = float(prices_arr[-1]) if len(prices_arr) > 0 else 0.0
        last_p = observed_price if observed_price is not None else p_fallback
        return 0.0, 0.0, 0.001, 999.0, 0.04, 0.02, 0.0, last_p, p_fallback, False

    log_p = np.log(prices_arr)
    eff_win = min(window_eq, max(5, len(prices_arr) // 2))
    s_logp = pd.Series(log_p)
    mu_e = s_logp.rolling(window=eff_win, min_periods=max(3, eff_win // 2)).mean().values

    # Regressão OLS com constante diretamente sobre o nível de log_p:
    # delta_log_p_t = alpha + gamma * log_p_{t-1} + u_t
    y_diff = np.diff(log_p)
    x_level = log_p[:-1]
    x_mean = float(np.mean(x_level))
    y_mean = float(np.mean(y_diff))
    x_cent = x_level - x_mean
    y_cent = y_diff - y_mean
    denom = float(np.sum(x_cent ** 2))

    if denom <= 1e-12 or len(y_diff) < 5:
        last_p = observed_price if observed_price is not None else float(prices_arr[-1])
        return 0.0, 0.0, 0.001, 999.0, 0.04, 0.02, 0.0, last_p, float(np.exp(mu_e[-1])), False

    gamma_hat = float(np.sum(x_cent * y_cent) / denom)
    alpha_hat = y_mean - gamma_hat * x_mean
    u_hat = y_diff - (alpha_hat + gamma_hat * x_level)
    dof = max(1, len(y_diff) - 2)
    se_gamma = float(np.sqrt((np.sum(u_hat ** 2) / dof) / denom))
    adf_tstat = gamma_hat / se_gamma if se_gamma > 0 else 0.0

    # Teste ADF (Augmented Dickey-Fuller) exato sobre log(P) com seleção de lags AIC
    adf_usado = False
    adf_critico_5pct = None
    if STATSMODELS_AVAILABLE and len(log_p) >= 25:
        try:
            adf_res = adfuller(log_p, maxlag=min(6, len(log_p) // 5), regression="c", autolag="AIC")
            if np.isfinite(adf_res[0]):
                adf_tstat = float(adf_res[0])
                if adf_significance_level is not None:
                    critical_key = f"{int(adf_significance_level * 100)}%"
                    adf_critico_5pct = float(adf_res[4][critical_key])
                    adf_usado = np.isfinite(adf_critico_5pct)
                else:
                    adf_usado = True
        except Exception:
            pass

    sigma_ou = float(np.std(u_hat, ddof=1)) if len(u_hat) > 2 else 0.02
    if not np.isfinite(sigma_ou) or sigma_ou <= 1e-6:
        sigma_ou = 0.02

    vol_barra = float(np.std(y_diff, ddof=1)) if len(y_diff) > 2 else 0.02
    if not np.isfinite(vol_barra) or vol_barra <= 1e-6:
        vol_barra = 0.02

    is_estacionario = (
        adf_usado
        and gamma_hat < -0.002
        and (
            adf_tstat < adf_critico_5pct
            if adf_significance_level is not None and adf_critico_5pct is not None
            else adf_tstat < -2.57
        )
    )

    if gamma_hat < -0.002:
        phi_ar1 = float(np.clip(1.0 + gamma_hat, 0.05, 0.998))
        theta_ou = float(-np.log(phi_ar1))
        half_life = float(min(500.0, np.log(2.0) / theta_ou))
        # Fórmula da variância estacionária exata AR(1): sigma_eq = sigma_u / sqrt(1 - phi^2)
        sigma_eq = float(sigma_ou / np.sqrt(max(1e-6, 1.0 - phi_ar1 ** 2)))
        mu_ou_uncond = -alpha_hat / gamma_hat
        if abs(mu_ou_uncond - log_p[-1]) <= 4.0 * sigma_eq:
            mu_target_log = 0.5 * mu_ou_uncond + 0.5 * float(mu_e[-1])
        else:
            mu_target_log = float(mu_e[-1])
    else:
        # Ativo em Passeio Aleatório / Tendência pura (sem reversão no nível)
        phi_ar1 = 1.0
        theta_ou = 0.001
        half_life = 999.0
        sigma_eq = float(vol_barra * np.sqrt(eff_win))
        mu_target_log = float(mu_e[-1])

    if not np.isfinite(sigma_eq) or sigma_eq <= 1e-6:
        sigma_eq = 0.02

    last_p = observed_price if observed_price is not None else float(prices_arr[-1])
    spread_last = float(np.log(last_p) - mu_target_log)
    z_last = float(spread_last / sigma_eq) if sigma_eq > 0 else 0.0
    if not np.isfinite(z_last):
        z_last = 0.0
    mu_reais = float(np.exp(mu_target_log))

    return adf_tstat, gamma_hat, theta_ou, half_life, sigma_eq, vol_barra, z_last, last_p, mu_reais, is_estacionario


def classificar_termometro_e_conselhos(z_score: float, preco_justo: float, sigma_eq: float, is_estacionario: bool):
    """
    Régua institucional unificada de Termômetro e Conselhos operacionais.
    """
    z = float(z_score)
    p_justo = float(preco_justo)
    sig = float(sigma_eq)

    if abs(z) > 3.5:
        termo = "MOVIMENTO BRUSCO ANORMAL (Cuidado!)"
        fora = "NÃO ENTRAR AGORA: Ação sofrendo oscilação extrema. Espere estabilizar."
        dentro = "SAIR AGORA (STOP DE PROTEÇÃO): Caiu além do limite seguro!" if z < 0 else "VENDER TUDO: Disparou muito acima do valor justo!"
    elif z <= -1.8:
        termo = "MUITO BARATA / FORTE DESCONTO"
        if is_estacionario:
            fora = f"ÓTIMA OPORTUNIDADE DE COMPRA! Está barata e tende a buscar R$ {p_justo:.2f}"
            dentro = f"SEGURAR (OU COMPRAR MAIS): Está barata com força p/ subir até R$ {p_justo:.2f}"
        else:
            fora = "EVITAR COMPRA: Está descontada, mas em tendência/passeio aleatório sem reversão confirmada."
            dentro = "ATENÇÃO: Sem estacionariedade confirmada. Proteja posição no stop."
    elif z >= 1.8:
        termo = "MUITO CARA / ESTICADA PARA CIMA"
        fora = "NÃO COMPRAR AGORA: Já esticou demais. Espere recuar."
        dentro = "VENDER E BOTAR O LUCRO NO BOLSO! Preço esticou bem acima do valor justo."
    elif abs(z) <= 0.25:
        termo = "NO PREÇO JUSTO (Equilíbrio)"
        fora = "AGUARDAR DESCONTO: O preço atual já é o preço de equilíbrio."
        dentro = "ATINGIU O PREÇO JUSTO: Bom momento p/ realizar lucro ou proteger ganho."
    elif z < -0.25:
        termo = "LEVEMENTE BARATA (Desconto pequeno)"
        fora = f"AGUARDAR MAIS DESCONTO: Ideal comprar perto de R$ {p_justo * np.exp(-1.8 * sig):.2f}"
        dentro = f"MANTER TRANQUILO: Rumo ao preço justo de R$ {p_justo:.2f}"
    else:
        termo = "LEVEMENTE CARA (Acima do justo)"
        fora = f"AGUARDAR RECUO: Ideal comprar perto de R$ {p_justo * np.exp(-1.8 * sig):.2f}"
        dentro = "MANTER E PREPARAR VENDA: Já está acima do preço justo."

    if is_estacionario:
        seguranca = "ALTA SEGURANÇA (Estacionariedade Confirmada)"
    else:
        seguranca = "TENDÊNCIA / PASSEIO ALEATÓRIO (Sem Reversão Confirmada)"

    return termo, fora, dentro, seguranca


@njit(fastmath=True)
def _numba_kalman_loop(p, r_cov):
    n = len(p)
    x_hat = p[0]
    v_hat = 0.0
    p00, p01, p10, p11 = 1.0, 0.0, 0.0, 1.0
    q00, q01, q10, q11 = 1e-4, 1e-5, 1e-5, 1e-4
    for i in range(1, n):
        x_pred = x_hat + v_hat
        v_pred = v_hat
        pp00 = p00 + p10 + p01 + p11 + q00
        pp01 = p01 + p11 + q01
        pp10 = p10 + p11 + q10
        pp11 = p11 + q11
        y = p[i] - x_pred
        s = pp00 + r_cov
        k0 = pp00 / s
        k1 = pp10 / s
        x_hat = x_pred + k0 * y
        v_hat = v_pred + k1 * y
        p00 = (1.0 - k0) * pp00
        p01 = (1.0 - k0) * pp01
        p10 = pp10 - k1 * pp00
        p11 = pp11 - k1 * pp01
    return x_hat, v_hat


def compute_kalman_filter(prices: np.ndarray, current_price: Optional[float] = None):
    """Filtra fechamentos e, se informado, atualiza o estado com a cotação atual separadamente."""
    p = np.maximum(np.array(prices, dtype=float), 0.01)
    if current_price is not None and (
        not np.isfinite(current_price) or current_price <= 0.0
    ):
        raise ValueError("current_price deve ser finito e positivo.")
    n = len(p)
    if n < 5:
        last_p = float(current_price) if current_price is not None else float(p[-1])
        return last_p, 0.0, 0.0
    log_p = np.log(p)
    r_cov = max(1e-5, float(np.var(np.diff(log_p)))) if n > 2 else 0.0004
    filter_log_p = log_p
    if current_price is not None:
        filter_log_p = np.append(log_p, np.log(current_price))
    x_hat_log, v_hat_log = _numba_kalman_loop(filter_log_p, r_cov)
    x_hat = round(float(np.exp(x_hat_log)), 2)
    last_p = float(current_price) if current_price is not None else float(p[-1])
    dev_pct = round((last_p / x_hat - 1.0) * 100.0, 2)
    return x_hat, round(float(v_hat_log), 4), dev_pct


def compute_hurst(ts_prices: np.ndarray, is_intraday: bool = False) -> float:
    """Expoente de Hurst via Variance-Time Plot com proteção contra bid-ask bounce intradiário."""
    arr = np.asarray(ts_prices, dtype=float)
    arr = arr[np.isfinite(arr) & (arr > 0)]
    if len(arr) < 30:
        return 0.50
    log_p = np.log(arr)
    lags = [6, 12, 24, 36, 48] if is_intraday else [2, 4, 8, 16, 24]
    valid_lags = []
    stds = []
    for lag in lags:
        if len(log_p) > lag + 10:
            diffs = log_p[lag:] - log_p[:-lag]
            s = float(np.std(diffs, ddof=1))
            if s > 1e-8 and np.isfinite(s):
                valid_lags.append(lag)
                stds.append(s)
    if len(valid_lags) >= 3:
        poly = np.polyfit(np.log(valid_lags), np.log(stds), 1)
        return float(np.clip(poly[0], 0.05, 0.95))
    return 0.50
