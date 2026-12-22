from concurrent.futures import ThreadPoolExecutor

from ser_cli import diagnostics as diag
from ser_cli import settings

from .bay import bay
from .eztv import eztv
from .knaben import knaben
from .models import INDEX_ERRORS, PartialResults
from .models import Release as Release
from .torrentscsv import torrentscsv


def search(show, s, e, providers=None):
    """Return ranked releases and names of failed or incomplete providers."""
    if providers is None:
        enabled = settings.current.providers
        providers = {
            settings.PROVIDERS[name]: fn
            for name, fn in [
                ("eztv", eztv),
                ("bay", bay),
                ("knaben", knaben),
                ("torrentscsv", torrentscsv),
            ]
            if name in enabled
        }
        if not providers:
            raise ValueError(
                "No providers enabled. Set SER_CLI_PROVIDERS to authorized sources "
                f"({','.join(settings.PROVIDERS)})."
            )

    def collect(name, fn):
        start = diag.monotonic()
        provider = name if name in settings.PROVIDERS.values() else "custom"
        rows = []
        try:
            rows.extend(fn(show, s, e))
        except PartialResults as exc:
            diag.event(
                "provider.partial",
                provider=provider,
                error=exc.__cause__ or exc,
                results=len(exc.rows),
                ms=diag.elapsed(start),
            )
            return exc.rows, True
        except INDEX_ERRORS as exc:
            diag.event(
                "provider.failure", provider=provider, error=exc, ms=diag.elapsed(start)
            )
            return rows, True
        diag.event(
            "provider.loaded",
            provider=provider,
            results=len(rows),
            ms=diag.elapsed(start),
        )
        return rows, False

    found, errors = {}, []
    with ThreadPoolExecutor(max_workers=len(settings.PROVIDERS)) as pool:
        jobs = {name: pool.submit(collect, name, fn) for name, fn in providers.items()}
        for name, job in jobs.items():
            rows, failed = job.result()
            if failed:
                errors.append(name)
            for row in rows:
                if row.key not in found or row.seeds > found[row.key].seeds:
                    found[row.key] = row
    order = (1080, 720, 2160, 480, 0)
    return sorted(
        found.values(),
        key=lambda r: (
            not r.seeds,
            order.index(r.height),
            -r.seeds,
            r.kind == "pack",
            r.size,
            r.key,
        ),
    ), errors
