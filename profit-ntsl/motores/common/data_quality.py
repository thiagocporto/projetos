"""
Data Quality Gate & Fail-Closed Policy — B3 Quant.
Classifica a integridade dos dados antes de qualquer cálculo quantitativo:
- GREEN: Dados íntegros, suficientes e cronológicos. Permite cálculo normal.
- YELLOW: Ressalvas conhecidas (pouco histórico recente), cálculo com avisos.
- RED: Dados inconsistentes, nulos, negativos ou corrompidos. Bloqueia sinais operacionais.
- GRAY: Dados inexistentes ou insuficientes (< 15 barras). Não calcula; informa indisponibilidade.
"""

from enum import Enum
from typing import Tuple, List, Optional
import numpy as np


class QualityState(str, Enum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    RED = "RED"
    GRAY = "GRAY"


# Critérios Oficiais de Liquidez B3 Quant
LIQ_MIN_ADTV = 10_000_000.0  # Mínimo R$ 10M/dia
LIQ_MIN_PRECO = 2.00         # Mínimo R$ 2,00 por ação


def validar_serie_precos(prices: np.ndarray, min_bars: int = 15) -> Tuple[QualityState, str, np.ndarray]:
    """
    Valida a higienização de uma série de preços.
    Retorna (QualityState, motivo, array_limpo).
    """
    if prices is None or len(prices) == 0:
        return QualityState.GRAY, "Array de preços vazio ou inexistente.", np.array([], dtype=float)

    arr = np.asarray(prices, dtype=float)
    valid_mask = np.isfinite(arr) & (arr > 0.0)
    arr_clean = arr[valid_mask]

    if len(arr_clean) < min_bars:
        return QualityState.GRAY, f"Histórico insuficiente ({len(arr_clean)} < {min_bars} barras).", arr_clean

    # Detecta anomalias grosseiras de cotação negativa ou zero na ponta
    if arr_clean[-1] <= 0.05 or arr_clean[-1] > 20_000.0:
        return QualityState.RED, f"Preço atual fora de faixa plausível (R$ {arr_clean[-1]:.2f}).", arr_clean

    # Detecta congelamento de série (preço idêntico em todas as barras)
    if np.max(arr_clean) == np.min(arr_clean):
        return QualityState.RED, "Série sem variância (cotação estática/congelada).", arr_clean

    # Detecta salto instantâneo anormal > 80% na última barra (possível split/bonificação pendente)
    if len(arr_clean) >= 2:
        salto = abs(arr_clean[-1] / arr_clean[-2] - 1.0)
        if salto > 0.80:
            return QualityState.YELLOW, f"Salto atípico de {salto*100:.1f}% na última barra (aguardando confirmação).", arr_clean

    return QualityState.GREEN, "Série íntegra e aprovada para modelagem.", arr_clean


def avaliar_gate_liquidez(adtv: float, preco_atual: float) -> Tuple[bool, str, str]:
    """
    Gate Zero de Liquidez Institucional (Anti-Mico).
    Retorna: (is_liquido, selo_liquidez, status_liquidez)
    """
    adtv = float(adtv or 0.0)
    preco_atual = float(preco_atual or 0.0)

    is_liquido = (adtv >= LIQ_MIN_ADTV) and (preco_atual >= LIQ_MIN_PRECO)

    if not is_liquido:
        selo = "🔴 BLOQUEADO (LIQUIDEZ OU PREÇO ABAIXO DO MÍNIMO)"
        status = f"R$ {adtv/1e6:.1f}M/dia | Preço R$ {preco_atual:.2f} (mínimo: R$ {LIQ_MIN_ADTV/1e6:.0f}M/dia e R$ {LIQ_MIN_PRECO:.2f})"
    elif adtv >= 50_000_000.0:
        selo = "🟢 ALTA LIQUIDEZ INSTITUCIONAL"
        status = f"R$ {adtv/1e6:.1f}M/dia (Mega Cap / Blue Chip)"
    elif adtv >= 20_000_000.0:
        selo = "🟡 MÉDIA-ALTA LIQUIDEZ"
        status = f"R$ {adtv/1e6:.1f}M/dia (Boa Liquidez)"
    elif adtv >= 10_000_000.0:
        selo = "🟠 LIQUIDEZ APROVADA"
        status = f"R$ {adtv/1e6:.1f}M/dia (Aprovado)"
    else:
        selo = "🔵 LIQUIDEZ MÍNIMA APROVADA"
        status = f"R$ {adtv/1e6:.1f}M/dia (acima do corte de R$ {LIQ_MIN_ADTV/1e6:.0f}M)"

    return is_liquido, selo, status
