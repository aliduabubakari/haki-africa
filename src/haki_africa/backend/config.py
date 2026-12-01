"""Runtime settings shared by the API and worker."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path


def file_digest(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class Settings:
    state: Path
    observed_report: Path | None = None
    observed_source: Path | None = None
    storage: str = "filesystem"
    s3_bucket: str | None = None
    s3_endpoint: str | None = None
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    observed_household: Path | None = None

    @classmethod
    def from_env(cls, *, state=None, observed_report=None, observed_source=None, observed_household=None):
        def path(value, key):
            configured = value or os.getenv(key)
            return Path(configured).expanduser().resolve() if configured else None

        settings = cls(
            state=path(state, "HAKI_STATE_DIR") or Path("runs/playground").resolve(),
            observed_report=path(observed_report, "HAKI_OBSERVED_REPORT"),
            observed_source=path(observed_source, "HAKI_OBSERVED_SOURCE"),
            observed_household=path(observed_household, "HAKI_OBSERVED_HOUSEHOLD"),
            storage=os.getenv("HAKI_ARTIFACT_STORAGE", "filesystem"),
            s3_bucket=os.getenv("HAKI_S3_BUCKET") or None,
            s3_endpoint=os.getenv("HAKI_S3_ENDPOINT") or None,
            allowed_hosts=tuple(host.strip() for host in
                                os.getenv("HAKI_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
                                if host.strip()),
        )
        if settings.storage not in ("filesystem", "s3"):
            raise ValueError("HAKI_ARTIFACT_STORAGE must be filesystem or s3")
        if settings.storage == "s3" and not settings.s3_bucket:
            raise ValueError("Set HAKI_S3_BUCKET when using S3 storage")
        if settings.observed_source and (
            not settings.observed_source.is_file() or settings.observed_source.suffix.lower() not in (".sav", ".dta")
        ):
            raise ValueError("The configured observed source must be a local MICS .sav or .dta file")
        if settings.observed_household and (
            settings.observed_source is None or not settings.observed_household.is_file()
            or settings.observed_household == settings.observed_source
            or settings.observed_household.suffix.lower() not in (".sav", ".dta")
        ):
            raise ValueError("Configure a separate local MICS household .sav or .dta file alongside the member file")
        if not settings.allowed_hosts:
            raise ValueError("HAKI_ALLOWED_HOSTS requires at least one host")
        return settings
