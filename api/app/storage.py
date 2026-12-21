"""File storage: a local folder by default, S3-compatible (SeaweedFS) when S3_ENDPOINT is set."""
from .config import settings


def _s3():
    import boto3

    s = settings()
    return boto3.client("s3", endpoint_url=s.s3_endpoint, aws_access_key_id=s.s3_access_key,
                        aws_secret_access_key=s.s3_secret_key, region_name="us-east-1")


def put(key: str, data: bytes) -> None:
    if settings().s3_endpoint:
        _s3().put_object(Bucket=settings().s3_bucket, Key=key, Body=data)
        return
    path = settings().files_dir / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def get(key: str) -> bytes:
    if settings().s3_endpoint:
        return _s3().get_object(Bucket=settings().s3_bucket, Key=key)["Body"].read()
    return (settings().files_dir / key).read_bytes()


def delete(key: str) -> None:
    if settings().s3_endpoint:
        _s3().delete_object(Bucket=settings().s3_bucket, Key=key)
    else:
        (settings().files_dir / key).unlink(missing_ok=True)
