"""Check bucket provisioning, including denied or unlicensed endpoints."""

import unittest
from unittest.mock import patch

from botocore.stub import ANY, Stubber

from haki_africa.backend.config import Settings
from haki_africa.backend.init_bucket import init_bucket
from haki_africa.backend.storage import S3Store


class BucketTests(unittest.TestCase):
    def setUp(self):
        env = {"AWS_ACCESS_KEY_ID": "local-test", "AWS_SECRET_ACCESS_KEY": "local-test",
               "AWS_DEFAULT_REGION": "us-east-1", "AWS_EC2_METADATA_DISABLED": "true",
               "HAKI_ARTIFACT_STORAGE": "s3", "HAKI_S3_BUCKET": "haki-artifacts"}
        patcher = patch.dict("os.environ", env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = Settings.from_env()
        self.store = S3Store("haki-artifacts", "http://127.0.0.1:19000")
        patcher = patch("haki_africa.backend.init_bucket.make_store", return_value=self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_creates_missing_bucket_and_is_safe_to_run_again(self):
        with Stubber(self.store.client) as s3:
            arguments = {"Bucket": "haki-artifacts"}
            s3.add_client_error("head_bucket", service_error_code="404", http_status_code=404,
                                expected_params=arguments)
            s3.add_response("create_bucket", {}, arguments)
            s3.add_response("head_bucket", {}, arguments)
            s3.add_response("put_object", {}, {**arguments, "Key": ANY, "Body": b""})
            s3.add_response("delete_object", {}, {**arguments, "Key": ANY})
            s3.add_response("head_bucket", {}, arguments)
            s3.add_response("put_object", {}, {**arguments, "Key": ANY, "Body": b""})
            s3.add_response("delete_object", {}, {**arguments, "Key": ANY})
            init_bucket(self.settings, timeout=0)
            init_bucket(self.settings, timeout=0)
            s3.assert_no_pending_responses()

    def test_denied_licence_does_not_create_new_bucket(self):
        with Stubber(self.store.client) as s3:
            s3.add_client_error("head_bucket", service_error_code="403", http_status_code=403,
                                expected_params={"Bucket": "haki-artifacts"})
            with self.assertRaisesRegex(ValueError, "server license"):
                init_bucket(self.settings, timeout=0)
            s3.assert_no_pending_responses()

    def test_existing_read_only_bucket_is_rejected(self):
        with Stubber(self.store.client) as s3:
            arguments = {"Bucket": "haki-artifacts"}
            s3.add_response("head_bucket", {}, arguments)
            s3.add_client_error("put_object", service_error_code="AccessDenied", http_status_code=403,
                                expected_params={**arguments, "Key": ANY, "Body": b""})
            with self.assertRaisesRegex(ValueError, "AccessDenied"):
                init_bucket(self.settings, timeout=0)
            s3.assert_no_pending_responses()
