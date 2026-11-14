"""
Gerenciador Central de Banco de Dados SQLite — B3 Quant.
Configurado com:
- Journal Mode: WAL (Write-Ahead Logging) para permitir leituras concorrentes em alta velocidade sem travar escritas.
- Synchronous: NORMAL (ótimo equilíbrio entre durabilidade e velocidade em disco local).
- Busy Timeout: 5000 ms.
- Foreign Keys: ON.
"""

import os
import time
import sqlite3
import contextlib
from typing import Generator, List, Dict, Any, Optional

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DB_DIR, "b3_quant_market.db")
SQLITE_BUSY_TIMEOUT_MS = int(os.getenv("SQLITE_BUSY_TIMEOUT_MS", "30000"))


def _is_lock_error(exc: sqlite3.OperationalError) -> bool:
    msg = str(exc).lower()
    return "locked" in msg or "busy" in msg


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    """Cria uma conexão com o SQLite aplicando diretrizes de concorrência, timeout e retry em lock."""
    last_err: Optional[sqlite3.OperationalError] = None
    for delay in (0.0, 0.1, 0.25, 0.5):
        if delay > 0:
            time.sleep(delay)
        try:
            conn = sqlite3.connect(db_path, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000.0)
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS};")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.OperationalError as exc:
            if not _is_lock_error(exc):
                raise
            last_err = exc
    raise last_err  # type: ignore[misc]


@contextlib.contextmanager
def db_session(db_path: str = DB_PATH) -> Generator[sqlite3.Connection, None, None]:
    """Gerenciador de contexto para transações atômicas seguras com rollback e retry de commit em lock."""
    conn = get_connection(db_path)
    try:
        yield conn
        for delay in (0.0, 0.1, 0.25, 0.5):
            if delay > 0:
                time.sleep(delay)
            try:
                conn.commit()
                break
            except sqlite3.OperationalError as exc:
                if not _is_lock_error(exc) or delay == 0.5:
                    raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database(db_path: str = DB_PATH) -> None:
    """Cria o esquema inicial de tabelas e índices otimizados."""
    with db_session(db_path) as conn:
        cursor = conn.cursor()

        # 1. Tabela Mestre de Ativos
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ativos (
            ticker TEXT PRIMARY KEY,
            nome_empresa TEXT,
            setor TEXT,
            is_ativo INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 2. Séries de Cotações Históricas (5m, 1D, 1WK)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS cotacoes_historicas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            timeframe TEXT NOT NULL, -- '5m', '1d', '1wk'
            timestamp TEXT NOT NULL, -- 'YYYY-MM-DD HH:MM' ou 'YYYY-MM-DD'
            close REAL NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            volume REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ticker) REFERENCES ativos (ticker) ON DELETE CASCADE,
            UNIQUE (ticker, timeframe, timestamp)
        );
        """)
        cursor.execute("DROP INDEX IF EXISTS idx_cotacoes_lookup;")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cotacoes_timeframe_ts ON cotacoes_historicas (timeframe, timestamp);")

        # 3. Métricas de Liquidez (Gate Zero / ADTV)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS liquidez (
            ticker TEXT PRIMARY KEY,
            adtv REAL NOT NULL,
            adtv_milhoes REAL NOT NULL,
            is_liquido INTEGER NOT NULL,
            selo_liquidez TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ticker) REFERENCES ativos (ticker) ON DELETE CASCADE
        );
        """)

        # 4. Proventos e Dividendos
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS proventos (
            ticker TEXT PRIMARY KEY,
            dy_12m REAL DEFAULT 0.0,
            dy_24m REAL DEFAULT 0.0,
            div_12m_reais REAL DEFAULT 0.0,
            selo_dividendos TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ticker) REFERENCES ativos (ticker) ON DELETE CASCADE
        );
        """)

        # 5. Múltiplos Contábeis Reais (Fundamentus)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS fundamentos (
            ticker TEXT PRIMARY KEY,
            pl REAL,
            pvp REAL,
            roe REAL,
            roic REAL,
            mrg_liq REAL,
            ev_ebitda REAL,
            liq_corr REAL,
            div_patr REAL,
            cresc_5a REAL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ticker) REFERENCES ativos (ticker) ON DELETE CASCADE
        );
        """)

        # 6. Indicadores Macroeconômicos (Banco Central SGS)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS macro_bcb (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            selic_anual REAL NOT NULL,
            ipca_12m REAL NOT NULL,
            juro_real_ex_ante REAL NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            igpm_12m REAL DEFAULT 1.47,
            dolar REAL DEFAULT 5.51,
            euro REAL DEFAULT 6.18,
            cdi_anual REAL DEFAULT 13.65,
            poupanca_12m REAL DEFAULT 6.17
        );
        """)
        existing_macro_cols = {
            r[1] for r in cursor.execute("PRAGMA table_info('macro_bcb')").fetchall()
        }
        for col_name, col_def in (
            ("igpm_12m", "REAL DEFAULT 1.47"),
            ("dolar", "REAL DEFAULT 5.51"),
            ("euro", "REAL DEFAULT 6.18"),
            ("cdi_anual", "REAL DEFAULT 13.65"),
            ("poupanca_12m", "REAL DEFAULT 6.17"),
        ):
            if col_name not in existing_macro_cols:
                cursor.execute(f"ALTER TABLE macro_bcb ADD COLUMN {col_name} {col_def};")

        # 7. Histórico e Snapshots de Sinais Quantitativos dos Motores
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS sinais_quant (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            horizonte TEXT NOT NULL, -- 'daytrade', 'swingtrade', 'position', 'semestral'
            last_price REAL NOT NULL,
            fair_price REAL NOT NULL,
            z_score REAL NOT NULL,
            potencial_pct REAL NOT NULL,
            termometro TEXT NOT NULL,
            seguranca TEXT NOT NULL,
            ideal_buy REAL,
            stop_price REAL,
            half_life_units REAL,
            unit_label TEXT,
            score REAL NOT NULL,
            score_ponderado REAL,
            conselho_fora TEXT,
            conselho_dentro TEXT,
            pilar_1_nome TEXT, pilar_1_val TEXT,
            pilar_2_nome TEXT, pilar_2_val TEXT,
            pilar_3_nome TEXT, pilar_3_val TEXT,
            pilar_4_nome TEXT, pilar_4_val TEXT,
            pilar_5_nome TEXT, pilar_5_val TEXT,
            sintese_veredito TEXT,
            sintese_pilares TEXT,
            timestamp_calculo TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ticker) REFERENCES ativos (ticker) ON DELETE CASCADE
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sinais_lookup ON sinais_quant (ticker, horizonte, timestamp_calculo);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sinais_timestamp ON sinais_quant (timestamp_calculo);")

        # 8. Log de Execuções e Auditoria do Orquestrador
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS execucoes_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            componente TEXT NOT NULL,
            status TEXT NOT NULL, -- 'SUCCESS', 'WARNING', 'ERROR'
            duracao_segundos REAL,
            mensagem TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_execucoes_timestamp ON execucoes_log (timestamp);")


def verificar_integridade(db_path: str = DB_PATH) -> bool:
    """Roda PRAGMA integrity_check no banco de dados."""
    with db_session(db_path) as conn:
        res = conn.execute("PRAGMA integrity_check;").fetchone()
        return bool(res and res[0] == "ok")


if __name__ == "__main__":
    init_database()
    print(f"Banco SQLite inicializado com sucesso em: {DB_PATH}")
    print(f"Integridade do Banco: {'OK' if verificar_integridade() else 'FALHA'}")
