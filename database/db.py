"""SQLite access. All values are passed as bound parameters."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")
METRIC_COLS = ("avg_wait", "avg_queue", "max_queue", "throughput_vph", "arrived", "served", "unserved")


class Database:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.init()

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init(self):
        with closing(self.connect()) as c, c:
            c.executescript(SCHEMA.read_text(encoding="utf-8"))

    def _query(self, sql, args=()):
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def _execute(self, sql, args=()):
        with closing(self.connect()) as c, c:
            cur = c.execute(sql, args)
            return cur.lastrowid, cur.rowcount

    @staticmethod
    def _decode(row, *fields):
        for f in fields:
            row[f] = json.loads(row[f])
        return row

    # datasets
    def add_dataset(self, name, source, filename, rows, report):
        return self._execute("INSERT INTO datasets(name, source, filename, rows, report) VALUES (?,?,?,?,?)",
                             (name, source, filename, rows, json.dumps(report)))[0]

    def datasets(self):
        return [self._decode(r, "report") for r in self._query("SELECT * FROM datasets ORDER BY id DESC")]

    def dataset(self, i):
        rows = self._query("SELECT * FROM datasets WHERE id = ?", (i,))
        return self._decode(rows[0], "report") if rows else None

    def delete_dataset(self, i):
        return self._execute("DELETE FROM datasets WHERE id = ?", (i,))[1] > 0

    # models
    def add_model(self, dataset_id, filename, report):
        return self._execute("INSERT INTO model_runs(dataset_id, filename, report) VALUES (?,?,?)",
                             (dataset_id, filename, json.dumps(report)))[0]

    def models(self):
        sql = ("SELECT m.*, d.name AS dataset_name, d.source AS data_source FROM model_runs m "
               "JOIN datasets d ON d.id = m.dataset_id ORDER BY m.id DESC")
        return [self._decode(r, "report") for r in self._query(sql)]

    def model(self, i):
        return next((m for m in self.models() if m["id"] == i), None)

    def model_files(self, dataset_id):
        return [r["filename"] for r in self._query("SELECT filename FROM model_runs WHERE dataset_id = ?", (dataset_id,))]

    # experiments
    def add_experiment(self, kind, name, demand_source, request, result, metrics):
        with closing(self.connect()) as c, c:  # one transaction
            eid = c.execute(
                "INSERT INTO optimization_experiments(kind, name, demand_source, request, result) VALUES (?,?,?,?,?)",
                (kind, name, demand_source, json.dumps(request), json.dumps(result))).lastrowid
            for m in metrics:
                c.execute(
                    f"INSERT INTO simulation_metrics(experiment_id, algorithm, split, {', '.join(METRIC_COLS)}) "
                    f"VALUES ({', '.join('?' * (3 + len(METRIC_COLS)))})",
                    (eid, m["algorithm"], m["split"], *(m[k] for k in METRIC_COLS)))
        return eid

    def experiments(self, kind=None, limit=200):
        sql = "SELECT id, kind, name, demand_source, created_at FROM optimization_experiments"
        args = []
        if kind:
            sql += " WHERE kind = ?"
            args.append(kind)
        rows = self._query(sql + " ORDER BY id DESC LIMIT ?", (*args, limit))
        for r in rows:
            r["metrics"] = self.metrics(r["id"])
        return rows

    def experiment(self, i):
        rows = self._query("SELECT * FROM optimization_experiments WHERE id = ?", (i,))
        if not rows:
            return None
        row = self._decode(rows[0], "request", "result")
        row["metrics"] = self.metrics(i)
        return row

    def metrics(self, experiment_id):
        return self._query("SELECT * FROM simulation_metrics WHERE experiment_id = ? ORDER BY id", (experiment_id,))

    def delete_experiment(self, i):
        return self._execute("DELETE FROM optimization_experiments WHERE id = ?", (i,))[1] > 0

    # settings
    def get_settings(self):
        return {r["key"]: json.loads(r["value"]) for r in self._query("SELECT * FROM settings")}

    def set_setting(self, key, value):
        self._execute("INSERT INTO settings(key, value) VALUES (?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))

    def clear_settings(self):
        self._execute("DELETE FROM settings")
