"""Bounded single-worker executor for the private editor."""
import secrets
import threading
import time
from collections import deque

class Cancelled(Exception):
    pass

class StorageBusy(Exception):
    """Admission is durable but the worker could not claim it yet."""

class RenderQueue:
    def __init__(self, capacity=3, retention=24):
        self.capacity=capacity
        self.retention=retention
        self.lock=threading.Lock()
        self.tasks={}
        self.pending=deque()
        self.worker=None
        self.closed=False

    def busy(self):
        with self.lock:
            return any(t["status"] in ("queued","running","cancelling") for t in self.tasks.values())

    def submit(self, project, work, on_finish=None, scope=None, *, admit=None, claim=None):
        with self.lock:
            active=[t for t in self.tasks.values() if t["status"] in ("queued","running","cancelling")]
            if self.closed or len(active)>=self.capacity or any(t["project"]==project and t["scope"]==scope for t in active):
                raise ValueError("Render queue full or project already rendering")
            # Start under the lock, before charging an attempt. The worker cannot
            # consume a request until admission has finished and released the lock.
            if self.worker is None:
                worker = threading.Thread(target=self._run, daemon=True)
                worker.start()
                self.worker = worker
            ident = admit() if admit else secrets.token_hex(16)
            # Existing export URLs refer to the latest export for each project.
            for key,t in list(self.tasks.items()):
                if t["project"]==project and t["scope"]==scope and t not in active:
                    del self.tasks[key]
            while len(self.tasks)>=self.retention:
                old=next((k for k,t in self.tasks.items() if t not in active),None)
                if old is None:
                    break
                del self.tasks[old]
            self.tasks[ident]={"project":project,"scope":scope,"status":"queued","progress":0,
                               "cancel":threading.Event(),"work":work,"result":None,"on_finish":on_finish,
                               "claim":claim}
            self.pending.append(ident)
            return ident

    def status(self, ident, scope=None):
        with self.lock:
            t=self.tasks[ident]
            if t["scope"]!=scope:
                raise KeyError("Unknown render")
            return {k:t[k] for k in ("status","progress","result")}

    def cancel(self, ident, scope=None):
        with self.lock:
            t=self.tasks[ident]
            if t["scope"]!=scope:
                raise KeyError("Unknown render")
            if t["status"]=="queued":
                # Commit cancellation first. A failed write must not acknowledge
                # cancellation while leaving a replayable snapshot on disk.
                if t["on_finish"] is not None:
                    t["on_finish"]("cancelled")
                    t.pop("on_finish")
                t["cancel"].set()
                t["status"]="cancelled"
                self.pending.remove(ident)
                t.pop("work",None)
                t.pop("claim",None)
            elif t["status"]=="running":
                t["cancel"].set()
                t["status"]="cancelling"
            return t["status"]

    @staticmethod
    def _notify(task,status):
        callback=task.pop("on_finish",None)
        if callback is not None:
            try:
                callback(status)
            except Exception:
                # Keep worker alive; accepted usage stays counted conservatively.
                import logging
                logging.exception("Render outcome accounting failed")

    def _run(self):
        while True:
            with self.lock:
                if not self.pending:
                    self.worker=None
                    return
                t = self.tasks[self.pending[0]]
                try:
                    if t["claim"]:
                        t["claim"]()
                except StorageBusy:
                    # Keep the job cancellable and protect its working assets.
                    # Release the lock while waiting for the private ledger.
                    retry = True
                except Exception:
                    self.pending.popleft()
                    self._notify(t, "failed")
                    t["status"] = "failed"
                    t.pop("claim")
                    t.pop("work")
                    continue
                else:
                    retry = False
                    self.pending.popleft()
                    t.pop("claim")
                    t["status"] = "running"
            if retry:
                time.sleep(.5)
                continue
            def progress(value):
                with self.lock:
                    t["progress"]=max(t["progress"],min(99,max(0,int(value))))
            try:
                result=t["work"](t["cancel"],progress)
                status="completed"
            except Cancelled:
                result=None
                status="cancelled"
            except Exception:
                result=None
                status="failed"
            with self.lock:
                self._notify(t,status)
                t["status"]=status
                t["result"]=result
                if status=="completed":
                    t["progress"]=100
                t.pop("work",None)

    def forget(self, project, scope=None):
        with self.lock:
            for ident, task in list(self.tasks.items()):
                if task["project"] == project and task["scope"] == scope and "work" not in task:
                    del self.tasks[ident]

    def shutdown(self, *, preserve_pending=False):
        with self.lock:
            self.closed=True
            if preserve_pending:
                # Leave waiting requests in their ledgers for the next process.
                while self.pending:
                    del self.tasks[self.pending.popleft()]
            keys=[(k,t["scope"]) for k,t in self.tasks.items() if t["status"] in ("queued","running")]
            worker=self.worker
        for key,scope in keys:
            self.cancel(key,scope)
        if worker:
            worker.join()
