import logging
import os
from pathlib import Path
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)


class StorageError(RuntimeError):
    """Raised when a validated document cannot be stored safely."""


def upload_text_file(file_path: str, original_filename: str) -> tuple[str, str]:
    """Upload a validated text file to S3 and return its bucket and object key."""
    bucket = os.getenv("S3_DOCUMENT_BUCKET")
    if not bucket:
        logger.error("S3_DOCUMENT_BUCKET is not configured")
        raise StorageError("Document storage is not configured")

    key = f"uploads/{uuid4().hex}.txt"
    try:
        boto3.client(
            "s3", region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        ).upload_file(
            file_path,
            bucket,
            key,
            ExtraArgs={
                "ContentType": "text/plain; charset=utf-8",
                "Metadata": {"original-filename": Path(original_filename).name},
            },
        )
    except (BotoCoreError, ClientError, OSError) as exc:
        logger.exception("Failed to upload document to S3")
        raise StorageError("Unable to store the document") from exc

    logger.info("Document uploaded to S3", extra={"bucket": bucket, "key": key})
    return bucket, key
