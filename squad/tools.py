"""Tools agents are allowed to call. Every SQL statement is budgeted and traced."""
from __future__ import annotations
import time, urllib.request, os
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rel = lambda p: os.path.relpath(p, REPO) if os.path.abspath(p).startswith(REPO) else os.path.basename(p)
import duckdb

TLC_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_{month}.parquet"


def valid_parquet(path):
    try:
        import pyarrow.parquet as pq
        pq.ParquetFile(path).metadata.num_rows
        return True
    except Exception:
        return False


class Tools:
    def __init__(self, run, agent):
        self.run, self.agent = run, agent
        self.con = duckdb.connect()

    def sql(self, step, label, query, params=None):
        self.run.count_sql(step)
        t = time.time()
        rows = self.con.execute(query, params or []).fetchall()
        cols = [d[0] for d in self.con.description]
        self.run.event(step, self.agent, "tool_call", {"tool": "duckdb.sql", "label": label, "sql": " ".join(query.split())[:900],
                                                       "rows": len(rows), "seconds": round(time.time() - t, 2)})
        return cols, rows

    def fetch_source(self, step, month, dest_dir="data"):
        path = os.path.join(dest_dir, f"yellow_tripdata_{month}.parquet")
        if os.path.exists(path) and not valid_parquet(path):
            self.run.event(step, self.agent, "tool_call", {"tool": "fs.discard_corrupt_cache", "path": rel(path)})
            os.remove(path)
        if os.path.exists(path):
            self.run.event(step, self.agent, "tool_call", {"tool": "fs.exists", "path": rel(path), "cached": True})
            return path
        url = TLC_URL.format(month=month)
        os.makedirs(dest_dir, exist_ok=True)
        t = time.time()
        urllib.request.urlretrieve(url, path + ".part")
        if not valid_parquet(path + ".part"):
            os.remove(path + ".part")
            raise OSError("downloaded file is not a readable parquet file (truncated download?)")
        os.replace(path + ".part", path)
        self.run.event(step, self.agent, "tool_call", {"tool": "http.download", "url": url, "path": rel(path), "bytes": os.path.getsize(path), "seconds": round(time.time() - t, 1)})
        return path
