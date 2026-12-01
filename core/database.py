import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config_manager import get_data_dir


class DatabaseManager:
    """
    Banco de dados SQLite local otimizado (WAL + conexão persistente thread-safe + índices):
    1. Inventário de Produtos (Etiquetas Rápidas + dados opcionais ANVISA RDC 216/2004)
    2. Histórico e Acompanhamento de Impressões (status, cópias, mm/metros de bobina gastos)
    3. Modelos Personalizados (Construtor Parte-por-Parte)
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (get_data_dir() / "printai_pro.db")
        self._lock = threading.RLock()
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()
        self._seed_initial_data_if_empty()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA temp_store=MEMORY")
            conn.execute("PRAGMA busy_timeout=5000")
            self._conn = conn
        return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

    def _init_db(self) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    validity_days INTEGER NOT NULL DEFAULT 3,
                    category TEXT DEFAULT 'Geral',
                    storage_info TEXT DEFAULT '',
                    default_responsible TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    times_printed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS print_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    copies INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    connection_info TEXT DEFAULT '',
                    height_mm REAL NOT NULL DEFAULT 0.0,
                    error_message TEXT DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Recibo',
                    blocks_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_products_cat_name ON products(category, name)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_history_status_date ON print_history(status, created_at)")
            conn.commit()

    def _seed_initial_data_if_empty(self) -> None:
        """Cadastra alguns produtos iniciais de exemplo apenas no primeiro uso."""
        flag_file = self.db_path.parent / ".seeded_v1"
        if flag_file.exists():
            return
        with self._lock:
            conn = self._get_conn()
            count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            if count == 0:
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                samples = [
                    ("Molho da Casa Artesanal", 3, "Cozinha", "Refrigerado até 4°C", ""),
                    ("Bolo no Pote (Chocolate)", 5, "Confeitaria", "Refrigerado até 4°C", ""),
                    ("Frango Desfiado Temperado", 3, "Preparo", "Refrigerado até 4°C", ""),
                    ("Massa Fresca Congelada", 30, "Congelados", "Congelado -18°C", ""),
                    ("Brigadeiro Gourmet", 7, "Confeitaria", "Temperatura Ambiente", ""),
                    ("Suco Natural Detox", 2, "Bebidas", "Refrigerado até 4°C", ""),
                ]
                conn.executemany(
                    """
                    INSERT INTO products (name, validity_days, category, storage_info, default_responsible, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [(n, d, c, s, r, now) for (n, d, c, s, r) in samples],
                )
                conn.commit()
        try:
            flag_file.write_text("ok", encoding="utf-8")
        except Exception:
            pass

    # ---------------- INVENTÁRIO DE PRODUTOS ----------------
    def list_products(self, search: str = "", category: str = "") -> List[Dict[str, Any]]:
        query = "SELECT * FROM products WHERE 1=1"
        params: List[Any] = []
        if search.strip():
            query += " AND (LOWER(name) LIKE ? OR LOWER(category) LIKE ?)"
            term = f"%{search.strip().lower()}%"
            params.extend([term, term])
        if category.strip() and category != "Todas":
            query += " AND category = ?"
            params.append(category.strip())
        query += " ORDER BY name COLLATE NOCASE ASC"
        with self._lock:
            rows = self._get_conn().execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_categories(self) -> List[str]:
        with self._lock:
            rows = self._get_conn().execute(
                "SELECT DISTINCT category FROM products WHERE category != '' ORDER BY category COLLATE NOCASE"
            ).fetchall()
            return [r[0] for r in rows]

    def add_product(
        self,
        name: str,
        validity_days: int,
        category: str = "Geral",
        storage_info: str = "",
        default_responsible: str = "",
        notes: str = "",
    ) -> int:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            conn = self._get_conn()
            cur = conn.execute(
                """
                INSERT INTO products (name, validity_days, category, storage_info, default_responsible, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name.strip(),
                    max(0, int(validity_days)),
                    category.strip() or "Geral",
                    storage_info.strip(),
                    default_responsible.strip(),
                    notes.strip(),
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def update_product(
        self,
        product_id: int,
        name: str,
        validity_days: int,
        category: str = "Geral",
        storage_info: str = "",
        default_responsible: str = "",
        notes: str = "",
    ) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                UPDATE products
                SET name = ?, validity_days = ?, category = ?, storage_info = ?, default_responsible = ?, notes = ?
                WHERE id = ?
                """,
                (
                    name.strip(),
                    max(0, int(validity_days)),
                    category.strip() or "Geral",
                    storage_info.strip(),
                    default_responsible.strip(),
                    notes.strip(),
                    int(product_id),
                ),
            )
            conn.commit()

    def delete_product(self, product_id: int) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute("DELETE FROM products WHERE id = ?", (int(product_id),))
            conn.commit()

    def increment_product_printed(self, product_id: int, count: int = 1) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE products SET times_printed = times_printed + ? WHERE id = ?",
                (max(1, int(count)), int(product_id)),
            )
            conn.commit()

    # ---------------- HISTÓRICO & ESTATÍSTICAS DE IMPRESSÃO ----------------
    def log_print_job(
        self,
        job_type: str,
        title: str,
        copies: int,
        status: str,
        connection_info: str = "",
        height_mm: float = 0.0,
        error_message: str = "",
    ) -> int:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            conn = self._get_conn()
            cur = conn.execute(
                """
                INSERT INTO print_history (created_at, job_type, title, copies, status, connection_info, height_mm, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    job_type,
                    title,
                    max(1, int(copies)),
                    status,
                    connection_info,
                    round(float(height_mm), 1),
                    error_message,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_history(self, limit: int = 150, status_filter: str = "Todos") -> List[Dict[str, Any]]:
        query = "SELECT * FROM print_history"
        params: List[Any] = []
        if status_filter and status_filter != "Todos":
            query += " WHERE status = ?"
            params.append(status_filter)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        with self._lock:
            rows = self._get_conn().execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_dashboard_stats(self) -> Dict[str, Any]:
        today_prefix = datetime.now().strftime("%Y-%m-%d")
        with self._lock:
            conn = self._get_conn()
            total_jobs = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(copies), 0), COALESCE(SUM(height_mm), 0) FROM print_history WHERE status = 'Concluído'"
            ).fetchone()
            today_jobs = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(copies), 0), COALESCE(SUM(height_mm), 0) FROM print_history WHERE status = 'Concluído' AND created_at LIKE ?",
                (f"{today_prefix}%",),
            ).fetchone()
            canceled_count = conn.execute(
                "SELECT COUNT(*) FROM print_history WHERE status = 'Cancelado'"
            ).fetchone()[0]
            error_count = conn.execute(
                "SELECT COUNT(*) FROM print_history WHERE status = 'Erro'"
            ).fetchone()[0]
            top_product_row = conn.execute(
                "SELECT name, times_printed FROM products WHERE times_printed > 0 ORDER BY times_printed DESC LIMIT 1"
            ).fetchone()

        return {
            "total_jobs": int(total_jobs[0] or 0),
            "total_copies": int(total_jobs[1] or 0),
            "total_meters": round(float(total_jobs[2] or 0.0) / 1000.0, 2),
            "today_jobs": int(today_jobs[0] or 0),
            "today_copies": int(today_jobs[1] or 0),
            "today_meters": round(float(today_jobs[2] or 0.0) / 1000.0, 2),
            "canceled_jobs": int(canceled_count or 0),
            "error_jobs": int(error_count or 0),
            "top_product": f"{top_product_row['name']} ({top_product_row['times_printed']}x)"
            if top_product_row
            else "—",
        }

    def clear_history(self) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute("DELETE FROM print_history")
            conn.commit()

    # ---------------- MODELOS PERSONALIZADOS ----------------
    def save_custom_template(self, name: str, category: str, blocks: List[Dict[str, Any]]) -> int:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        payload = json.dumps(blocks, ensure_ascii=False)
        with self._lock:
            conn = self._get_conn()
            existing = conn.execute(
                "SELECT id FROM custom_templates WHERE LOWER(name) = LOWER(?)", (name.strip(),)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE custom_templates SET category = ?, blocks_json = ?, updated_at = ? WHERE id = ?",
                    (category, payload, now, existing["id"]),
                )
                conn.commit()
                return int(existing["id"])
            cur = conn.execute(
                "INSERT INTO custom_templates (name, category, blocks_json, updated_at) VALUES (?, ?, ?, ?)",
                (name.strip(), category, payload, now),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_custom_templates(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._get_conn().execute("SELECT * FROM custom_templates ORDER BY updated_at DESC").fetchall()
            result = []
            for r in rows:
                item = dict(r)
                try:
                    item["blocks"] = json.loads(item["blocks_json"])
                except Exception:
                    item["blocks"] = []
                result.append(item)
            return result

    def delete_custom_template(self, template_id: int) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute("DELETE FROM custom_templates WHERE id = ?", (int(template_id),))
            conn.commit()

