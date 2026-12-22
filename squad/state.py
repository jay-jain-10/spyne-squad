"""Durable run state (SQLite) + append-only trace. Kill -9 safe: every step is committed atomically."""
from __future__ import annotations
import json, os, sqlite3, time, hashlib


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


class Budget(Exception):
    pass


class Run:
    def __init__(self, run_dir, budgets):
        self.dir = run_dir
        os.makedirs(run_dir, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(run_dir, "state.db"))
        self.db.executescript(
            """create table if not exists meta(k text primary key, v text);
               create table if not exists steps(name text primary key, status text, output text, started real, finished real);
               create table if not exists events(id integer primary key autoincrement, ts real, step text, agent text, kind text, detail text);"""
        )
        self.budgets = budgets
        self.t0 = time.time()
        self.sql_calls = int(self.meta("sql_calls") or 0)
        self.step_execs = int(self.meta("step_execs") or 0)  # persisted across resume: the step budget is per RUN, not per process
        self.trace_path = os.path.join(run_dir, "trace.jsonl")

    # ---- meta
    def meta(self, k):
        r = self.db.execute("select v from meta where k=?", (k,)).fetchone()
        return r[0] if r else None

    def set_meta(self, k, v):
        self.db.execute("insert or replace into meta values(?,?)", (k, str(v)))
        self.db.commit()

    def reset(self):
        self.db.executescript("delete from steps; delete from events; delete from meta;")
        self.db.commit()
        open(self.trace_path, "w").close()
        self.sql_calls = 0
        self.step_execs = 0

    # ---- steps (the checkpoint unit)
    def done(self, name):
        r = self.db.execute("select output from steps where name=? and status='done'", (name,)).fetchone()
        return json.loads(r[0]) if r else None

    def finish(self, name, output, started):
        self.db.execute("insert or replace into steps values(?,?,?,?,?)", (name, "done", json.dumps(output), started, time.time()))
        self.db.commit()

    def check_budget(self, step):
        self.step_execs += 1
        self.set_meta("step_execs", self.step_execs)
        if self.step_execs > self.budgets["max_steps"]:
            raise Budget(f"step budget exhausted ({self.budgets['max_steps']}) at {step}")
        if time.time() - self.t0 > self.budgets["max_wall_seconds"]:
            raise Budget(f"wall-clock budget exhausted at {step}")

    def count_sql(self, step):
        self.sql_calls += 1
        self.set_meta("sql_calls", self.sql_calls)
        if self.sql_calls > self.budgets["max_sql_calls"]:
            raise Budget(f"SQL call budget exhausted ({self.budgets['max_sql_calls']}) at {step}")

    # ---- trace
    def event(self, step, agent, kind, detail):
        ts = time.time()
        self.db.execute("insert into events(ts,step,agent,kind,detail) values(?,?,?,?,?)", (ts, step, agent, kind, json.dumps(detail, default=str)))
        self.db.commit()
        with open(self.trace_path, "a") as f:
            f.write(json.dumps({"ts": round(ts, 3), "step": step, "agent": agent, "kind": kind, "detail": detail}, default=str) + "\n")

    def step_total(self):
        return self.db.execute("select count(*) from steps where status='done'").fetchone()[0]

    def step_seconds(self):
        return self.db.execute("select coalesce(sum(finished-started),0) from steps").fetchone()[0]
