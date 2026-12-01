"""Filesystem and S3 implementations for immutable run artifacts."""

import json
import mimetypes
import os
import shutil
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from uuid import UUID

from .config import file_digest


def media_type(name):
    if name.endswith(".py"):
        return "text/x-python"
    if name.endswith(".ipynb"):
        return "application/x-ipynb+json"
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def validate_key(key):
    path = PurePosixPath(key)
    if path.is_absolute() or not path.parts or ".." in path.parts or str(path) != key:
        raise ValueError("invalid artifact key")
    return path


def run_prefix(run_id):
    if UUID(run_id).hex != run_id:
        raise ValueError("invalid run ID")
    return f"{run_id}/"


class FilesystemStore:
    name = "filesystem"

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key, source):
        target = self.root / validate_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        path = None
        try:
            with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
                path = Path(temp.name)
                with source.open("rb") as data:
                    shutil.copyfileobj(data, temp)
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(path, target)
        finally:
            if path is not None:
                path.unlink(missing_ok=True)

    def open(self, key):
        return (self.root / validate_key(key)).open("rb")

    def delete_run(self, run_id):
        directory = self.root / run_prefix(run_id)
        try:
            shutil.rmtree(directory)
        except FileNotFoundError:
            if directory.exists():
                raise

    def ready(self):
        return self.root.is_dir() and os.access(self.root, os.R_OK | os.W_OK | os.X_OK)


class S3Store:
    name = "s3"

    def __init__(self, bucket, endpoint):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.client = boto3.client(
            "s3", endpoint_url=endpoint,
            config=Config(
                connect_timeout=3, read_timeout=15, retries={"total_max_attempts": 2},
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required", response_checksum_validation="when_required",
            ),
        )

    def put(self, key, source):
        validate_key(key)
        self.client.upload_file(str(source), self.bucket, key, ExtraArgs={"ContentType": media_type(source.name)})

    def open(self, key):
        validate_key(key)
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"]

    def delete_run(self, run_id):
        prefix = run_prefix(run_id)
        previous = None
        while True:
            page = self.client.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
            keys = tuple(item["Key"] for item in page.get("Contents", []))
            if not keys:
                return
            if keys == previous:
                raise OSError("S3 run artifacts are still present after deletion")
            previous = keys
            objects = [{"Key": key} for key in keys]
            result = self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objects, "Quiet": True})
            if result.get("Errors"):
                raise OSError("Some S3 run artifacts could not be deleted")

    def ready(self):
        self.client.head_bucket(Bucket=self.bucket)
        return True


def make_store(settings):
    if settings.storage == "s3":
        return S3Store(settings.s3_bucket, settings.s3_endpoint)
    return FilesystemStore(settings.state / "artifacts")


def publish(store, job, files):
    result = {}
    for kind, source in files.items():
        directory = "datasets/" if kind.startswith("dataset-") else ""
        key = f"{job['id']}/{job['token']}/{directory}{source.name}"
        store.put(key, source)
        result[kind] = {"key": key, "filename": source.name, "media_type": media_type(source.name),
                        "size": source.stat().st_size, "sha256": file_digest(source)}
    return result


def read_json(store, artifact):
    with store.open(artifact["key"]) as stream:
        return json.load(stream)
