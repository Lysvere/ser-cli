from ser_cli import diagnostics as diag
from .models import INDEX_ERRORS, PartialResults, Release as Release
from .eztv import eztv
from .bay import bay

from ser_cli import settings
from concurrent.futures import ThreadPoolExecutor

def search(show,s,e,providers=None):
    if providers is None:
        enabled = settings.current.providers
        providers = {name:fn for name,fn in [('EZTV',eztv),('Bay',bay)] if name.lower() in enabled}
        if not providers:
            raise ValueError('No providers enabled. Set SER_CLI_PROVIDERS to authorized sources (eztv,bay).')

    def collect(name,fn):
        start = diag.monotonic()
        provider = name if name in ("EZTV","Bay") else "custom"
        rows = []
        try:
            rows.extend(fn(show,s,e))
        except PartialResults as exc:
            diag.event("provider.partial", provider=provider, error=exc.__cause__ or exc, results=len(exc.rows), ms=diag.elapsed(start))
            return exc.rows, True
        except INDEX_ERRORS as exc:
            diag.event("provider.failure", provider=provider, error=exc, ms=diag.elapsed(start))
            return rows, True
        diag.event("provider.loaded", provider=provider, results=len(rows), ms=diag.elapsed(start))
        return rows, False

    found, errors = {}, []
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name:pool.submit(collect,name,fn) for name,fn in providers.items()}
        for name,job in jobs.items():
            rows, failed = job.result()
            if failed:
                errors.append(name)
            for row in rows:
                if row.key not in found or row.seeds > found[row.key].seeds:
                    found[row.key] = row
    order = (1080,720,2160,480,0)
    return sorted(found.values(),key=lambda r:(not r.seeds,order.index(r.height),
                  -r.seeds,r.kind == 'pack',r.size,r.key)), errors
