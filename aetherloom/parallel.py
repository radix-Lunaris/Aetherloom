"""Bounded transfer workers; progress stays on the orchestration thread."""
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED

DEFAULT_TRANSFER_WORKERS=32
MAX_TRANSFER_WORKERS=256

def transfer_workers(value):
    return max(1,min(MAX_TRANSFER_WORKERS,int(value)))

def transfer(items,worker,workers=DEFAULT_TRANSFER_WORKERS):
    iterator=iter(items)
    workers=transfer_workers(workers)
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='Aetherloom transfer') as pool:
        pending=set()
        def submit():
            try:item=next(iterator)
            except StopIteration:return False
            pending.add(pool.submit(worker,item));return True
        for _ in range(workers):
            if not submit():break
        try:
            while pending:
                done,pending=wait(pending,return_when=FIRST_COMPLETED)
                for future in done:
                    result=future.result()
                    yield result
                    submit()
        except BaseException:
            for future in pending:future.cancel()
            raise
