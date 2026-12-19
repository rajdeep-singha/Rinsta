"""Who does the slow work: this machine, or the Modal worker.

A task is a named function in api.store that needs the video on disk. start()
sets one going and returns; call() waits for it; fan() runs one task over many
inputs at once. With RUNNER=local they run here. With RUNNER=modal they run in
the worker, which reads and writes the same store.
"""
import threading
from concurrent.futures import ThreadPoolExecutor

from cricreel import config

REMOTE = config.RUNNER == "modal"


def _task(name):
    from api import store
    return store.TASKS[name]


def _worker():
    import modal
    return modal.Function.from_name(config.MODAL_APP, "run")


def start(name, *args):
    if REMOTE:
        _worker().spawn(name, list(args))
    else:
        threading.Thread(target=_task(name), args=args, daemon=True).start()


def call(name, *args):
    if REMOTE:
        return _worker().remote(name, list(args))
    return _task(name)(*args)


def fan(name, rows, done=None):
    """Run the task once per row of arguments. Results come back in the order given."""
    out = []
    if REMOTE:
        for result in _worker().starmap([(name, list(row)) for row in rows]):
            out.append(result)
            if done:
                done(len(out))
        return out
    task = _task(name)
    with ThreadPoolExecutor(max_workers=1) as pool:
        for result in pool.map(lambda row: task(*row), rows):
            out.append(result)
            if done:
                done(len(out))
    return out
