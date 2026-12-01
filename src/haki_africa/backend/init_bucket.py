"""One-shot S3 bucket provisioning for a standalone deployment."""

import logging
import time
from uuid import uuid4

from .storage import make_store


def init_bucket(settings, *, timeout=60):
    if settings.storage != "s3":
        raise ValueError("Bucket initialization requires HAKI_ARTIFACT_STORAGE=s3")
    from botocore.exceptions import BotoCoreError, ClientError

    store = make_store(settings)
    deadline = time.monotonic() + timeout
    last_error = "no response"
    while True:
        try:
            try:
                store.ready()
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") not in ("404", "NotFound", "NoSuchBucket"):
                    raise
                region = store.client.meta.region_name
                args = {} if region in (None, "us-east-1") else {
                    "CreateBucketConfiguration": {"LocationConstraint": region}
                }
                try:
                    store.client.create_bucket(Bucket=store.bucket, **args)
                except ClientError as create_error:
                    if create_error.response.get("Error", {}).get("Code") != "BucketAlreadyOwnedByYou":
                        raise
                store.ready()
            probe = f"_haki_checks/{uuid4().hex}"
            store.client.put_object(Bucket=store.bucket, Key=probe, Body=b"")
            store.client.delete_object(Bucket=store.bucket, Key=probe)
            logging.getLogger(__name__).info("Artifact bucket is writable")
            return
        except ClientError as exc:
            last_error = exc.response.get("Error", {}).get("Code", type(exc).__name__)
        except (BotoCoreError, OSError) as exc:
            last_error = type(exc).__name__
        if time.monotonic() >= deadline:
            raise ValueError(
                f"Artifact bucket is unavailable ({last_error}). Check the S3 endpoint, credentials, "
                "and, for AIStor, the server license."
            )
        time.sleep(2)
