"""
Consolidador Atômico e Publicador de Snapshots — B3 Quant (Etapa 5).
Responsabilidades:
1. Recebe os resultados dos motores (Day Trade, Swing, Position, Semestral).
2. Valida a integridade do conjunto (Schema, ausência de NaN, ordenação de Top 10).
3. Grava o 'api_dados.json' de forma 100% atômica (.tmp + os.replace).
4. Atualiza o espelho em 'app_mobile/api_dados.json'.
5. Salva os sinais históricos no SQLite (tabela sinais_quant).
"""

import sys
import os
import json
import time
import math
import datetime
from typing import Dict, Any, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "database"))

from database.db_manager import db_session

API_DADOS_LOCAL = os.path.join(BASE_DIR, "api_dados.json")
API_DADOS_APP = os.path.join(BASE_DIR, "app_mobile", "api_dados.json")


def _filtrar_top10(scanner_rows: List[Dict[str, Any]], horizonte: str = "") -> List[Dict[str, Any]]:
    """
    Filtra oportunidades aprovadas por critérios quantitativos e assimetria estatística real.
    Suporta radar bidirecional (Compra e Venda a Descoberto) para Day Trade.
    Aplica ordenação multicritério para desempate (Score, Potencial Líquido, Payoff e |Z-Score|).
    """
    candidatos = []
    for r in scanner_rows:
        if not r.get("Is_Liquido", False):
            continue
        score = float(r.get("Score_Ponderado", r.get("Score", -999.0)))
        if score < 50.0:  # Convicção tática mínima
            continue
        if horizonte == "swingtrade" and not r.get("Signal_Eligible", False):
            continue
        
        last_p = float(r.get("LastPrice", 0.0))
        fair_p = float(r.get("FairPrice", 0.0))
        direcao = r.get("Direcao", "COMPRA")

        # Para Day Trade: Suporte bidirecional (Compra / Long e Venda / Short)
        if horizonte == "daytrade":
            if not r.get("Is_Estacionario", False):
                continue
            pot_liq = float(r.get("PotencialPct_Liquido", 0.0))
            if pot_liq <= 0.0:
                continue
            if float(r.get("Payoff_Ratio", 0.0)) < 1.2:
                continue
            if direcao == "COMPRA" and fair_p <= last_p:
                continue
            if direcao == "VENDA" and fair_p >= last_p:
                continue
            if direcao not in ("COMPRA", "VENDA"):
                continue
        else:
            # Horizontes direcionais comprados clássicos
            if fair_p <= last_p:
                continue

        candidatos.append(r)

    # Chave de ordenação multicritério estrita (Blindagem contra empates e viés alfabético):
    # 1. Score de Confluência (decrescente)
    # 2. Potencial Líquido / Potencial % (decrescente)
    # 3. Payoff Ratio (decrescente)
    # 4. Magnitude do afastamento estatístico (|Z-Score|, favorecendo maior assimetria de reversão)
    def _chave_desempate(item):
        s = float(item.get("Score_Ponderado", item.get("Score", 0.0)))
        p = float(item.get("PotencialPct_Liquido", item.get("PotencialPct", 0.0)))
        payoff = float(item.get("Payoff_Ratio", 0.0))
        abs_z = abs(float(item.get("ZScore", 0.0)))
        return (s, p, payoff, abs_z)

    candidatos.sort(key=_chave_desempate, reverse=True)
    return [dict(it) for it in candidatos[:10]]


SINAIS_RETENTION_DAYS = int(os.getenv("SINAIS_RETENTION_DAYS", "14"))


def _inserir_sinais_cursor(cursor, scanner_rows: List[Dict[str, Any]], horizonte: str) -> None:
    if not scanner_rows:
        return
    batch = []
    for r in scanner_rows:
        batch.append((
            r["Ticker"],
            horizonte,
            float(r["LastPrice"]),
            float(r["FairPrice"]),
            float(r["ZScore"]),
            float(r["PotencialPct"]),
            r["Termometro"],
            r["Seguranca"],
            float(r.get("IdealBuy", 0.0)),
            float(r.get("StopPrice", 0.0)),
            float(r.get("HalfLife_Units", 0.0)),
            r.get("UnitLabel", ""),
            float(r["Score"]),
            float(r.get("Score_Ponderado", r["Score"])),
            r.get("ConselhoFora", ""),
            r.get("ConselhoDentro", ""),
            r.get("Pilar_Nome_1", ""), r.get("Pilar_Valor_1", ""),
            r.get("Pilar_Nome_2", ""), r.get("Pilar_Valor_2", ""),
            r.get("Pilar_Nome_3", ""), r.get("Pilar_Valor_3", ""),
            r.get("Pilar_Nome_4", ""), r.get("Pilar_Valor_4", ""),
            r.get("Pilar_Nome_5", ""), r.get("Pilar_Valor_5", ""),
            r.get("Sintese_Veredito", ""),
            r.get("Sintese_Pilares", "")
        ))
    cursor.executemany("""
        INSERT INTO sinais_quant (
            ticker, horizonte, last_price, fair_price, z_score, potencial_pct,
            termometro, seguranca, ideal_buy, stop_price, half_life_units, unit_label,
            score, score_ponderado, conselho_fora, conselho_dentro,
            pilar_1_nome, pilar_1_val, pilar_2_nome, pilar_2_val,
            pilar_3_nome, pilar_3_val, pilar_4_nome, pilar_4_val,
            pilar_5_nome, pilar_5_val, sintese_veredito, sintese_pilares
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, batch)


def salvar_sinais_sqlite(scanner_rows: List[Dict[str, Any]], horizonte: str):
    """Persiste os sinais calculados na tabela sinais_quant do SQLite para histórico e auditoria."""
    with db_session() as conn:
        _inserir_sinais_cursor(conn.cursor(), scanner_rows, horizonte)


def salvar_todos_sinais_sqlite(
    horizontes_rows: List[Tuple[str, List[Dict[str, Any]]]],
    retention_days: int = SINAIS_RETENTION_DAYS,
    db_path: Optional[str] = None,
) -> int:
    """Persiste todos os horizontes em uma única transação e aplica retenção em sinais_quant."""
    session_cm = db_session(db_path) if db_path else db_session()
    with session_cm as conn:
        cursor = conn.cursor()
        for horizonte, rows in horizontes_rows:
            _inserir_sinais_cursor(cursor, rows, horizonte)
        if retention_days > 0:
            cursor.execute(
                "DELETE FROM sinais_quant WHERE timestamp_calculo < datetime('now', '-' || ? || ' days')",
                (int(retention_days),),
            )
            return cursor.rowcount
    return 0


def _construir_cotacoes_diarias(
    horizontes_rows: List[List[Dict[str, Any]]],
    hoje: datetime.date,
) -> Dict[str, Dict[str, Any]]:
    """Calcula a variação da sessão contra o fechamento anterior, sem usar potencial do modelo."""
    cotacoes_por_ticker: Dict[str, Dict[str, Any]] = {}
    for rows in horizontes_rows:
        for item in rows:
            ticker = str(item.get("Ticker", "")).strip()
            if not ticker:
                continue
            try:
                preco = float(item.get("LastPrice", 0.0))
            except (TypeError, ValueError):
                continue
            if not math.isfinite(preco) or preco <= 0.0:
                continue

            fonte = str(item.get("Fonte_Cotacao", "")).lower()
            frescor = str(item.get("Frescor_Status", "")).upper()
            prioridade = (
                0 if frescor == "AO_VIVO" and fonte in ("dde", "yahoo")
                else 1 if fonte in ("dde", "yahoo") and frescor in ("FECHAMENTO_REC", "FECHAMENTO_HIST")
                else 2
            )
            anterior = cotacoes_por_ticker.get(ticker)
            if anterior is not None and anterior["prioridade"] <= prioridade:
                continue
            cotacoes_por_ticker[ticker] = {
                "preco": preco,
                "fonte": fonte,
                "frescor": frescor,
                "prioridade": prioridade,
            }

    if not cotacoes_por_ticker:
        return {}

    tickers = list(cotacoes_por_ticker)
    placeholders = ",".join("?" for _ in tickers)
    limite_timestamp = f"{hoje.isoformat()} 23:59:59"
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT ticker, timestamp, close
            FROM (
                SELECT ticker, timestamp, close,
                       ROW_NUMBER() OVER (
                           PARTITION BY ticker ORDER BY timestamp DESC
                       ) AS rn
                FROM cotacoes_historicas
                WHERE timeframe = '1d'
                  AND ticker IN ({placeholders})
                  AND timestamp < ?
            )
            WHERE rn <= 2
            ORDER BY ticker, timestamp DESC
            """,
            (*tickers, limite_timestamp),
        ).fetchall()

    historico: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        try:
            fechamento = float(row["close"])
            data = datetime.date.fromisoformat(str(row["timestamp"])[:10])
        except (TypeError, ValueError):
            continue
        if math.isfinite(fechamento) and fechamento > 0.0:
            historico.setdefault(row["ticker"], []).append({
                "data": data,
                "fechamento": fechamento,
            })

    resultado: Dict[str, Dict[str, Any]] = {}
    for ticker, cotacao in cotacoes_por_ticker.items():
        barras = historico.get(ticker, [])
        if not barras:
            continue

        fonte = cotacao["fonte"]
        frescor = cotacao["frescor"]
        cotacao_confiavel = (
            fonte in ("dde", "yahoo")
            and frescor in ("AO_VIVO", "FECHAMENTO_REC", "FECHAMENTO_HIST")
        )
        barra_atual = barras[0]
        barra_anterior = barras[1] if len(barras) > 1 else None
        ao_vivo = frescor == "AO_VIVO"

        if cotacao_confiavel and ao_vivo:
            preco = cotacao["preco"]
            fechamento_anterior = next(
                (barra for barra in barras if barra["data"] < hoje),
                None,
            )
        elif cotacao_confiavel and barra_atual["data"] == hoje:
            preco = cotacao["preco"]
            fechamento_anterior = barra_anterior
        else:
            preco = barra_atual["fechamento"]
            fechamento_anterior = barra_anterior

        referencia = (
            fechamento_anterior["fechamento"]
            if fechamento_anterior is not None
            else None
        )
        variacao_pct = (
            (preco / referencia - 1.0) * 100.0
            if referencia is not None and referencia > 0.0
            else None
        )
        if variacao_pct is not None and not math.isfinite(variacao_pct):
            variacao_pct = None
        resultado[ticker] = {
            "price": round(preco, 4),
            "previous_close": round(referencia, 4) if referencia is not None else None,
            "change_pct": round(variacao_pct, 6) if variacao_pct is not None else None,
            "reference_date": (
                fechamento_anterior["data"].isoformat()
                if fechamento_anterior is not None
                else None
            ),
            "source": fonte or "daily_history",
            "freshness": frescor or "UNKNOWN",
        }

    return resultado


def consolidar_e_publicar(
    scan_dt: List[Dict[str, Any]],
    scan_sw: List[Dict[str, Any]],
    scan_pos: List[Dict[str, Any]],
    scan_sem: List[Dict[str, Any]],
    macro_info: Dict[str, Any] = None
) -> bool:
    """
    Consolida os 4 horizontes e gera o api_dados.json de forma atômica.
    """
    now = datetime.datetime.now().astimezone()
    now_str = now.strftime("%d/%m/%Y %H:%M:%S")
    generated_at = now.isoformat(timespec="seconds")

    # 1. Recupera Macro BCB do SQLite se não fornecido
    if not macro_info:
        with db_session() as conn:
            row = conn.execute("SELECT selic_anual, ipca_12m, igpm_12m, juro_real_ex_ante, juro_real_liquido, dolar, euro, cdi_anual, poupanca_12m FROM macro_bcb ORDER BY id DESC LIMIT 1;").fetchone()
            if row:
                selic = float(row["selic_anual"])
                ipca = float(row["ipca_12m"])
                igpm = float(row["igpm_12m"]) if "igpm_12m" in row.keys() and row["igpm_12m"] is not None else 1.47
                dolar = float(row["dolar"]) if "dolar" in row.keys() and row["dolar"] is not None else 5.51
                euro = float(row["euro"]) if "euro" in row.keys() and row["euro"] is not None else 6.18
                cdi = float(row["cdi_anual"]) if "cdi_anual" in row.keys() and row["cdi_anual"] is not None else 13.65
                poupanca = float(row["poupanca_12m"]) if "poupanca_12m" in row.keys() and row["poupanca_12m"] is not None else 6.17
                
                # Equação de Fisher: (1 + i) / (1 + pi) - 1
                juro_real_calculado = ((1.0 + selic / 100.0) / (1.0 + ipca / 100.0) - 1.0) * 100.0
                macro_info = {
                    "selic_anual": selic,
                    "ipca_12m": ipca,
                    "igpm_12m": igpm,
                    "juro_nominal": selic,
                    "juro_real_liquido": round(juro_real_calculado, 2),
                    "juro_real_ex_ante": float(row["juro_real_ex_ante"]),
                    "dolar": dolar,
                    "euro": euro,
                    "cdi_anual": cdi,
                    "poupanca_12m": poupanca
                }
            else:
                macro_info = {
                    "selic_anual": 13.75,
                    "ipca_12m": 4.58,
                    "igpm_12m": 1.47,
                    "juro_nominal": 13.75,
                    "juro_real_liquido": 8.77,
                    "juro_real_ex_ante": 6.50,
                    "dolar": 5.51,
                    "euro": 6.18,
                    "cdi_anual": 13.65,
                    "poupanca_12m": 6.17
                }

    # 2. Monta os Top 10 de cada horizonte
    top10_dt = _filtrar_top10(scan_dt, horizonte="daytrade")
    top10_sw = _filtrar_top10(scan_sw, horizonte="swingtrade")
    top10_pos = _filtrar_top10(scan_pos, horizonte="position")
    top10_sem = _filtrar_top10(scan_sem, horizonte="semestral")

    # 3. Monta o Dicionário de Radares
    radar_dt = {r["Ticker"]: r for r in scan_dt}
    radar_sw = {r["Ticker"]: r for r in scan_sw}
    radar_pos = {r["Ticker"]: r for r in scan_pos}
    radar_sem = {r["Ticker"]: r for r in scan_sem}
    hoje_brt = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=-3))
    ).date()
    cotacoes_diarias = _construir_cotacoes_diarias(
        [scan_dt, scan_sw, scan_pos, scan_sem],
        hoje_brt,
    )

    # Carrega Radar de Inteligência de Mercado Consolidado se existir
    radar_inteligencia = {}
    path_inteligencia = os.path.join(BASE_DIR, "inteligencia_mercado", "radar_inteligencia_consolidado.json")
    if os.path.exists(path_inteligencia):
        try:
            with open(path_inteligencia, "r", encoding="utf-8") as f_int:
                radar_inteligencia = json.load(f_int)
        except Exception:
            pass

    payload = {
        "timestamp": now_str,
        "generated_at": generated_at,
        "snapshot_metadata": {
            "schema_version": 1,
            "pipeline": "modular_quant_orchestrator",
            "generated_at": generated_at,
            "criterios_elegibilidade": {
                "adtv_minimo_reais": 10_000_000.0,
                "preco_minimo_reais": 2.0,
                "score_minimo": 50.0,
                "daytrade_payoff_minimo": 1.2,
                "daytrade_exige_estacionariedade": True,
                "swingtrade_exige_cotacao_atual_e_estacionariedade": True,
                "swingtrade_stop_operacional_validado": False,
                "swingtrade_stop_fallback_status": "FALLBACK_REFERENCE_ONLY",
                "criterio_desempate": [
                    "Score_Ponderado",
                    "PotencialPct_Liquido",
                    "Payoff_Ratio",
                    "|ZScore|",
                ],
            },
            "aviso_stop": "StopPrice é uma referência estatística informativa; o sistema não executa ordens automáticas.",
        },
        "total_assets": len(radar_sw),
        "source": "Nelogica Profit DDE + SQLite WAL + Banco Central SGS + Fundamentus",
        "macro_bcb": macro_info,
        "radar_inteligencia": radar_inteligencia,
        "todos_ativos": sorted(list(radar_sw.keys())),
        "curto_prazo_daytrade": {
            "timeframe": "5m",
            "unit": "minutos",
            "top10": top10_dt
        },
        "medio_prazo_swingtrade": {
            "timeframe": "1d",
            "unit": "dias úteis",
            "top10": top10_sw
        },
        "medio_longo_position": {
            "timeframe": "1wk",
            "unit": "semanas",
            "top10": top10_pos
        },
        "longo_prazo_position": {
            "timeframe": "1wk",
            "unit": "semanas",
            "top10": top10_pos
        },
        "longo_prazo_semestral": {
            "timeframe": "6m",
            "unit": "semestres",
            "top10": top10_sem
        },
        "radar_curto": radar_dt,
        "radar_medio": radar_sw,
        "radar_position": radar_pos,
        "radar_longo": radar_sem,
        "radar_semestral": radar_sem,
        "cotacoes_diarias": cotacoes_diarias,
        "carteira_padrao": ["BBAS3", "PETR4", "VALE3", "ITUB4", "WEGE3", "RADL3", "BBDC4", "B3SA3", "PRIO3", "SUZB3"]
    }

    # 4. Gravação atômica dos snapshots local e de deploy.
    try:
        def escrever_snapshot_atomicamente(path: str):
            tmp_path = path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())

            with open(tmp_path, "r", encoding="utf-8") as f_chk:
                chk_data = json.load(f_chk)
            for k in ("curto_prazo_daytrade", "medio_prazo_swingtrade", "medio_longo_position", "longo_prazo_semestral"):
                if k not in chk_data or not isinstance(chk_data[k].get("top10"), list):
                    raise ValueError(f"Falha na validação do snapshot: Chave '{k}' inválida ou ausente.")
            if chk_data.get("snapshot_metadata", {}).get("schema_version") != 1:
                raise ValueError("Falha na validação do snapshot: versão do schema ausente ou inválida.")
            os.replace(tmp_path, path)

        escrever_snapshot_atomicamente(API_DADOS_LOCAL)
        escrever_snapshot_atomicamente(API_DADOS_APP)

        print(f"[{now_str}] SNAPSHOT QUANT PUBLICADO COM SUCESSO (Gravação Atômica OK).")

        # Salva o histórico no SQLite em transação única + retenção automática
        try:
            removidos = salvar_todos_sinais_sqlite([
                ("daytrade", scan_dt),
                ("swingtrade", scan_sw),
                ("position", scan_pos),
                ("semestral", scan_sem),
            ])
            if removidos > 0:
                print(f"Retenção SQLite: {removidos} sinais antigos expurgados (> {SINAIS_RETENTION_DAYS} dias).")
        except Exception as e:
            print(f"Aviso histórico SQLite: {e}")

        return True

    except Exception as e:
        print(f"ERRO CRÍTICO NA CONSOLIDAÇÃO: {e}")
        for path in (API_DADOS_LOCAL + ".tmp", API_DADOS_APP + ".tmp"):
            if os.path.exists(path):
                os.remove(path)
        return False
