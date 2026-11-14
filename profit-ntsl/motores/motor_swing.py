"""
Motor Quantitativo — Médio Prazo (Swing Trade / Diário).
Cadência: A cada 5 minutos durante o pregão.
Fontes: Histórico Diário (1D) do SQLite + Preço em tempo real.
Pilares:
1. Ornstein-Uhlenbeck / AR(1) Diário (Z-Score e meia-vida em dias úteis).
2. Modelo de Mudança de Regime Oculto de Markov (GaussianHMM).
3. Filtro de Kalman Ótimo em Log-Preço (Nível e Taxa Log/dia sem lag).
4. Volatilidade Condicional GARCH(1,1) por Máxima Verossimilhança e Projeção 5d.
5. Retorno de Proventos (Dividendos 12m/24m).
"""

import sys
import os
import numpy as np
import logging
from typing import Dict, Any, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "database"))

from database.db_manager import db_session
from motores.common.data_quality import validar_serie_precos, avaliar_gate_liquidez, QualityState
from motores.common.econometria_math import (
    compute_asset_econometrics,
    classificar_termometro_e_conselhos,
    compute_kalman_filter
)

logging.getLogger("hmmlearn").setLevel(logging.ERROR)
logging.getLogger("hmmlearn.base").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)

try:
    from hmmlearn.hmm import GaussianHMM
    HMM_AVAILABLE = True
except Exception:
    HMM_AVAILABLE = False

try:
    from arch import arch_model
    ARCH_AVAILABLE = True
except Exception:
    ARCH_AVAILABLE = False


def _has_unadjusted_price_jump(prices: np.ndarray) -> bool:
    """Detecta saltos diários extremos que podem indicar evento corporativo não ajustado."""
    values = np.asarray(prices, dtype=float)
    if not np.all(np.isfinite(values) & (values > 0.0)):
        return True
    if len(values) < 2:
        return False
    ratios = values[1:] / values[:-1]
    return bool(np.any((ratios > 1.8) | (ratios < 0.2)))


def _compute_markov_regime(returns: np.ndarray):
    """GaussianHMM de 2 componentes; fallback não é tratado como confiança probabilística."""
    if len(returns) < 20:
        return "Lateral / Neutro (Fallback Amostra Curta)", 0.0, "NEUTRO", "Fallback"
    r = np.asarray(returns[-90:], dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 20:
        return "Lateral / Neutro (Fallback Amostra Curta)", 0.0, "NEUTRO", "Fallback"

    if HMM_AVAILABLE and len(r) >= 35:
        try:
            X = r.reshape(-1, 1)
            model = GaussianHMM(
                n_components=2,
                covariance_type="diag",
                n_iter=25,
                min_covar=1e-6,
                random_state=42,
            )
            model.fit(X)
            if not model.monitor_.converged:
                raise RuntimeError("GaussianHMM não convergiu em 25 iterações.")
            posteriors = model.predict_proba(X)
            means = model.means_.flatten()
            if not np.all(np.isfinite(posteriors)) or not np.all(np.isfinite(means)):
                raise ValueError("GaussianHMM retornou parâmetros não finitos.")
            bull_state = int(np.argmax(means))
            bear_state = 1 - bull_state
            p_bull = float(posteriors[-1, bull_state])
            p_bear = float(posteriors[-1, bear_state])
            recent_mean = float(np.mean(r[-10:]))
            if p_bull >= 0.62 and recent_mean > 0:
                return "Bullish (HMM Alta)", round(p_bull * 100.0, 1), "FAVORAVEL", "GaussianHMM"
            elif p_bear >= 0.62 and recent_mean < 0:
                return "Bearish (HMM Baixa)", round(p_bear * 100.0, 1), "ALERTA", "GaussianHMM"
            else:
                return (
                    "Lateral / Neutro (HMM Equilíbrio)",
                    round(max(p_bull, p_bear) * 100.0, 1),
                    "NEUTRO",
                    "GaussianHMM",
                )
        except Exception as exc:
            logger.warning(
                "GaussianHMM indisponível neste cálculo (%s): %s",
                type(exc).__name__,
                exc,
            )

    mean_r = np.mean(r)
    vol_r = np.std(r) + 1e-8
    recent_r = np.mean(r[-10:])
    z_trend = (recent_r - mean_r) / vol_r
    if z_trend > 0.45:
        return "Bullish (Fallback Analítico)", 0.0, "FAVORAVEL", "Fallback"
    elif z_trend < -0.45:
        return "Bearish (Fallback Analítico)", 0.0, "ALERTA", "Fallback"
    return "Lateral / Neutro (Fallback Analítico)", 0.0, "NEUTRO", "Fallback"


def _garch_parameters_are_interior(alpha: float, beta: float) -> bool:
    """Rejeita estimativas degeneradas ou na fronteira do GARCH(1,1) estacionário."""
    if not np.isfinite(alpha) or not np.isfinite(beta):
        return False
    tolerance = 1e-6
    return alpha > tolerance and beta > tolerance and alpha + beta < 1.0 - tolerance


def _compute_garch11_vol(returns: np.ndarray, current_price: float):
    """GARCH(1,1) MLE com projeção de 5 dias úteis e indicação explícita de fallback."""
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 15:
        vol_5d = 0.02 * np.sqrt(5.0)
        stop_garch = max(0.01, round(current_price * (1.0 - 2.0 * vol_5d), 2))
        return 2.0, round(vol_5d * 100.0, 2), stop_garch, "Fallback Amostra Curta"

    if ARCH_AVAILABLE and len(r) >= 40:
        try:
            r_pct = r * 100.0
            am = arch_model(r_pct, vol="Garch", p=1, q=1, mean="Zero", dist="normal", rescale=False)
            res = am.fit(disp="off", show_warning=False)
            if res.convergence_flag != 0:
                raise RuntimeError("estimação GARCH(1,1) não convergiu.")
            alpha = float(res.params.get("alpha[1]", np.nan))
            beta = float(res.params.get("beta[1]", np.nan))
            if not _garch_parameters_are_interior(alpha, beta):
                raise RuntimeError(
                    "estimação GARCH(1,1) degenerada ou na fronteira "
                    f"(alpha={alpha:.6g}, beta={beta:.6g})."
                )
            fcast = res.forecast(horizon=5, reindex=False)
            var_5d = float(np.sum(fcast.variance.values[-1, :]))
            vol_daily = float(res.conditional_volatility[-1])
            vol_5d = float(np.sqrt(max(1e-4, var_5d)))
            if np.isfinite(vol_daily) and np.isfinite(vol_5d) and 0.2 <= vol_daily <= 25.0:
                stop_garch = max(0.01, round(current_price * (1.0 - 2.0 * (vol_5d / 100.0)), 2))
                return round(vol_daily, 3), round(vol_5d, 2), stop_garch, "GARCH(1,1) MLE"
        except Exception as exc:
            logger.warning(
                "GARCH(1,1) falhou; usando GARCH com parâmetros fixos (%s): %s",
                type(exc).__name__,
                exc,
            )

    vl = float(np.var(r))
    alpha, beta = 0.08, 0.88
    omega = vl * (1.0 - alpha - beta)
    sig2 = vl
    for x in r:
        sig2 = omega + alpha * (x ** 2) + beta * sig2
    vol_daily = float(np.sqrt(max(1e-8, sig2)))
    vol_5d = vol_daily * np.sqrt(5.0)
    stop_garch = max(0.01, round(current_price * (1.0 - 2.0 * vol_5d), 2))
    return round(vol_daily * 100.0, 3), round(vol_5d * 100.0, 2), stop_garch, "Fallback GARCH fixo"


def run_motor_swingtrade(
    precos_atuais: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """Executa a modelagem do horizonte de Swing Trade para todos os ativos."""
    resultados = []

    with db_session() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT ticker, setor FROM ativos WHERE is_ativo = 1 ORDER BY ticker;")
        ativos = cursor.fetchall()

        liq_map = {r["ticker"]: r for r in cursor.execute("SELECT * FROM liquidez;").fetchall()}
        prov_map = {r["ticker"]: r for r in cursor.execute("SELECT * FROM proventos;").fetchall()}

        cursor.execute("""
            SELECT h.ticker, h.close
            FROM cotacoes_historicas AS h
            INNER JOIN ativos AS a ON a.ticker = h.ticker
            WHERE h.timeframe = '1d' AND a.is_ativo = 1
            ORDER BY h.ticker, h.timestamp ASC;
        """)
        raw_bars = cursor.fetchall()

    hist_1d = {}
    for r in raw_bars:
        hist_1d.setdefault(r["ticker"], []).append(r["close"])

    for row_ativo in ativos:
        tk = row_ativo["ticker"]
        try:
            p_series = np.array(hist_1d.get(tk, []), dtype=float)
        except (TypeError, ValueError):
            logger.warning("%s ignorado: histórico diário contém preço não numérico.", tk)
            continue

        if len(p_series) and not np.all(np.isfinite(p_series) & (p_series > 0.0)):
            logger.warning("%s ignorado: histórico diário contém preço inválido.", tk)
            continue

        if _has_unadjusted_price_jump(p_series):
            logger.warning(
                "%s ignorado: salto histórico acima de 80%%; validar ajuste por evento corporativo.",
                tk,
            )
            continue

        q_state, q_motivo, p_clean = validar_serie_precos(p_series, min_bars=20)
        if q_state != QualityState.GREEN:
            if q_state != QualityState.GRAY:
                logger.warning("%s ignorado pelo quality gate: %s", tk, q_motivo)
            continue

        p_now = float(p_clean[-1])
        has_current_quote = False
        if precos_atuais and tk in precos_atuais:
            try:
                preco_atual = float(precos_atuais[tk])
            except (TypeError, ValueError):
                preco_atual = float("nan")
            if np.isfinite(preco_atual) and 0.0 < preco_atual <= 20_000.0:
                ratio_atual = preco_atual / float(p_clean[-1])
                if ratio_atual > 1.8 or ratio_atual < 0.2:
                    logger.warning(
                        "%s ignorado: cotação atual diverge mais de 80%% do último fechamento.",
                        tk,
                    )
                    continue
                p_now = preco_atual
                has_current_quote = True

        adf_t, gam, theta, hl, sig_eq, vol_b, z_now, _, mu_now, is_estac = compute_asset_econometrics(
            p_clean,
            window_eq=21,
            current_price=p_now,
            adf_significance_level=0.05,
        )
        hl_dias = min(60.0, hl * 1.0)

        # Gate de Liquidez
        l_info = liq_map.get(tk, {})
        adtv = float(l_info["adtv"]) if l_info else 0.0
        is_liquido, selo_liq, status_liq = avaliar_gate_liquidez(adtv, p_now)

        # Proventos
        p_info = prov_map.get(tk, {})
        dy_12m = float(p_info["dy_12m"]) if p_info else 0.0
        dy_24m = float(p_info["dy_24m"]) if p_info else 0.0
        div_12m = float(p_info["div_12m_reais"]) if p_info else 0.0
        selo_div = str(p_info["selo_dividendos"]) if p_info else "⚪ FOCO EM CRESCIMENTO"

        ret_daily = np.diff(np.log(p_clean))

        # 1. Pontuação Ornstein-Uhlenbeck
        score_ou = min(35.0, 10.0 + (-z_now) * 12.0) if z_now < 0 else max(0.0, 10.0 - z_now * 5.0)
        if not is_estac:
            score_ou = min(score_ou, 12.0)

        # 2. Regime de Markov (HMM)
        mkv_regime, mkv_prob, mkv_sig, mkv_metodo = _compute_markov_regime(ret_daily)
        if mkv_metodo != "GaussianHMM":
            score_mkv = 0.0
        elif mkv_sig == "FAVORAVEL":
            score_mkv = 25.0
        elif mkv_sig == "NEUTRO":
            score_mkv = 15.0
        else:
            score_mkv = 5.0

        # 3. Filtro de Kalman
        kalman_px, kalman_vel, kalman_dev = compute_kalman_filter(p_clean, current_price=p_now)
        if kalman_vel > 0:
            score_kal = 20.0 if kalman_dev < 0 else 14.0
        elif abs(kalman_vel) < 0.005:
            score_kal = 10.0
        else:
            score_kal = 5.0

        # 4. Volatilidade GARCH(1,1) MLE
        garch_daily, garch_5d, garch_stop, garch_metodo = _compute_garch11_vol(ret_daily, p_now)
        if garch_metodo != "GARCH(1,1) MLE":
            score_gar = 0.0
        elif 3.0 <= garch_5d <= 9.0:
            score_gar = 20.0
        elif garch_5d < 3.0:
            score_gar = 12.0
        else:
            score_gar = 6.0

        score_st = round(score_ou + score_mkv + score_kal + score_gar, 1)

        termo, c_fora, c_dentro, seguranca = classificar_termometro_e_conselhos(z_now, mu_now, sig_eq, is_estac)

        if not is_liquido:
            score_st = -999.0
            sintese_veredito = "⚠️ BLOQUEADO: LIQUIDEZ OU PREÇO ABAIXO DO MÍNIMO"
            termo = "🚫 BLOQUEADO POR LIQUIDEZ"
            c_fora = f"NÃO COMPRAR: fora do critério de liquidez (R$ {adtv/1e6:.1f}M/dia; preço R$ {p_now:.2f})."
        elif not has_current_quote:
            score_st = min(score_st, 49.0)
            sintese_veredito = "⚠️ NÃO ELEGÍVEL: cotação atual indisponível"
        elif not is_estac:
            score_st = min(score_st, 49.0)
            sintese_veredito = "⚠️ NÃO ELEGÍVEL: reversão à média não confirmada"
        elif mkv_metodo == "GaussianHMM" and mkv_sig == "ALERTA" and z_now < -1.5:
            score_st = min(score_st, 45.0)
            sintese_veredito = "⚠️ REGIME BEARISH (EVITAR SWING)"
        elif score_st >= 75.0:
            sintese_veredito = "⭐ OPORTUNIDADE DE ALTA CONFLUÊNCIA"
        elif score_st >= 60.0:
            sintese_veredito = "BOA CONVICÇÃO TÁTICA"
        else:
            sintese_veredito = "NEUTRO / EQUILÍBRIO"

        gate_txt = f"0. GATE DE LIQUIDEZ:\n   • {selo_liq} | Volume Médio: R$ {adtv/1e6:.1f}M/dia"
        referencia_tipo = "Preço Justo OU" if is_estac else "Média móvel (não estacionária)"
        ou_txt = f"1. ORNSTEIN-UHLENBECK:\n   • Z-Score: {z_now:+.2f}σ | {referencia_tipo}: R$ {mu_now:.2f} | Meia-vida: ~{int(hl_dias)} dias úteis | ADF: {adf_t:.2f}"
        mkv_conf = f"{mkv_prob:.1f}%" if mkv_metodo == "GaussianHMM" else "não calibrada (fallback)"
        mkv_txt = f"2. REGIME DE MARKOV (HMM):\n   • Estado: {mkv_regime} | Posterior HMM: {mkv_conf}"
        kal_txt = f"3. FILTRO DE KALMAN:\n   • Nível: R$ {kalman_px:.2f} | Taxa Log: {kalman_vel:+.4f}/dia | Desvio: {kalman_dev:+.2f}%"
        if garch_metodo == "GARCH(1,1) MLE":
            stop_status = "ESTIMATE_NOT_VALIDATED"
            stop_display = "estimativa sem validação operacional"
        else:
            stop_status = "FALLBACK_REFERENCE_ONLY"
            stop_display = "fallback informativo; sem stop operacional"
        gar_txt = (
            f"4. VOLATILIDADE ({garch_metodo}):\n"
            f"   • Projeção 5d: ±{garch_5d:.2f}% | {stop_display}"
        )
        div_txt = f"5. RETORNO DE PROVENTOS:\n   • {selo_div} | DY 12m: {dy_12m:.1f}% | DY Médio 24m: {dy_24m:.1f}%"
        sintese_diag = f"{gate_txt}\n{ou_txt}\n{mkv_txt}\n{kal_txt}\n{gar_txt}\n{div_txt}"

        potencial_alta = (mu_now / p_now - 1.0) if p_now > 0 else 0.0

        resultados.append({
            "Ticker": tk,
            "LastPrice": round(p_now, 2),
            "FairPrice": round(mu_now, 2),
            "FairPrice_Type": "OU_ESTACIONARIO" if is_estac else "MEDIA_MOVEL_NAO_ESTACIONARIA",
            "PotencialPct": potencial_alta,
            "IdealBuy": round(mu_now * np.exp(-1.8 * sig_eq), 2),
            "StopPrice": garch_stop,
            "StopPrice_Operational": False,
            "StopPrice_Status": stop_status,
            "Termometro": termo,
            "ZScore": round(z_now, 2),
            "ADF_t": round(adf_t, 3),
            "HalfLife_Units": round(hl_dias, 1),
            "UnitLabel": "dias úteis",
            "SigmaEq": round(sig_eq, 5),
            "VolBarra": round(vol_b, 5),
            "Seguranca": seguranca,
            "Is_Estacionario": bool(is_estac),
            "Quality_State": q_state.value,
            "Quality_Reason": q_motivo,
            "Has_Current_Quote": has_current_quote,
            "Regime_Method": mkv_metodo,
            "GARCH_Method": garch_metodo,
            "Signal_Eligible": bool(
                is_liquido and has_current_quote and is_estac and score_st >= 50.0
            ),
            "ConselhoFora": c_fora,
            "ConselhoDentro": c_dentro,
            "Score": score_st,
            "Score_Ponderado": score_st,
            "Pilar_Nome_1": "1. Ornstein-Uhlenbeck",
            "Pilar_Valor_1": f"Z={z_now:+.2f}σ (~{int(hl_dias)} dias)",
            "Pilar_Nome_2": "2. Regime Markov (HMM)",
            "Pilar_Valor_2": f"{mkv_regime.split('(')[0].strip()} | Posterior HMM: {mkv_conf}",
            "Pilar_Nome_3": "3. Filtro de Kalman",
            "Pilar_Valor_3": f"R$ {kalman_px:.2f} (Vel: {kalman_vel:+.3f})",
            "Pilar_Nome_4": "4. Volatilidade GARCH(1,1)",
            "Pilar_Valor_4": f"±{garch_5d:.1f}% em 5d ({stop_display})",
            "Pilar_Nome_5": "5. Retorno de Proventos",
            "Pilar_Valor_5": f"DY 12m: {dy_12m:.1f}%",
            "DY_12M": dy_12m,
            "DY_24M": dy_24m,
            "Div_12M_Reais": div_12m,
            "Selo_Dividendos": selo_div,
            "Sintese_Pilares": sintese_diag,
            "Sintese_Veredito": sintese_veredito,
            "ADTV": round(adtv, 2),
            "ADTV_Milhoes": round(adtv / 1e6, 2),
            "Selo_Liquidez": selo_liq,
            "Status_Liquidez": status_liq,
            "Is_Liquido": is_liquido
        })

    return resultados


if __name__ == "__main__":
    res = run_motor_swingtrade()
    candidatos = [
        r for r in res
        if r["Signal_Eligible"] and r["FairPrice"] > r["LastPrice"]
    ]
    candidatos.sort(key=lambda x: x["Score"], reverse=True)
    print(f"Motor Swing Trade executado: {len(res)} ativos avaliados. Top 3:")
    for i, it in enumerate(candidatos[:3], 1):
        print(f"  {i}º: {it['Ticker']:6s} | Preço R$ {it['LastPrice']:.2f} -> Justo R$ {it['FairPrice']:.2f} | Score: {it['Score']}")
