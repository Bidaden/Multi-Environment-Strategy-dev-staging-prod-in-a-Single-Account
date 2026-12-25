import json
import os
from datetime import datetime, timezone
import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")
ssm = boto3.client("ssm")

PROJECT_NAME = os.environ.get("PROJECT_NAME", "multienv")
ALLOWED = {("dev", "staging"), ("staging", "prod")}


def _resp(code, body):
    print(json.dumps(body, ensure_ascii=False))
    return {"statusCode": code, "body": json.dumps(body, ensure_ascii=False)}


def _param(name):
    return ssm.get_parameter(Name=name)["Parameter"]["Value"]


def lambda_handler(event, context):
    src = str(event.get("source_env", "")).strip().lower()
    dst = str(event.get("target_env", "")).strip().lower()
    cfg = str(event.get("config_file", "config.txt")).strip().lstrip("/")
    dry = bool(event.get("dry_run", False))

    if not src or not dst:
        return _resp(400, {"status": "REJECTED", "reason": "Missing source_env or target_env"})

    if (src, dst) not in ALLOWED:
        return _resp(403, {
            "status": "BLOCKED_BY_GUARDRAIL",
            "source_env": src,
            "target_env": dst,
            "reason": f"{src}->{dst} denied; allowed: dev->staging, staging->prod",
        })

    if "/" in cfg or ".." in cfg or not cfg:
        return _resp(400, {"status": "REJECTED", "reason": "Invalid config_file name"})

    try:
        sb = _param(f"/{PROJECT_NAME}/{src}/s3/config-bucket")
        db = _param(f"/{PROJECT_NAME}/{dst}/s3/config-bucket")
        ver = _param(f"/{PROJECT_NAME}/{src}/app/version")
        mode = _param(f"/{PROJECT_NAME}/{dst}/meta/mode")
        sk, dk = f"{src}/{cfg}", f"{dst}/{cfg}"

        res = {
            "status": "DRY_RUN_OK" if dry else "PROMOTED",
            "project": PROJECT_NAME,
            "source_env": src,
            "target_env": dst,
            "target_mode": mode,
            "promoted_version": ver,
            "source_s3": f"s3://{sb}/{sk}",
            "target_s3": f"s3://{db}/{dk}",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "request_id": getattr(context, "aws_request_id", "local"),
        }

        if dry:
            return _resp(200, res)

        s3.copy_object(
            Bucket=db,
            Key=dk,
            CopySource={"Bucket": sb, "Key": sk},
            MetadataDirective="COPY",
        )
        s3.put_object(
            Bucket=db,
            Key=f"{dst}/promotion-audit.json",
            Body=json.dumps(res, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        ssm.put_parameter(
            Name=f"/{PROJECT_NAME}/{dst}/app/version",
            Value=ver,
            Type="String",
            Overwrite=True,
        )
        return _resp(200, res)

    except ClientError as exc:
        err = exc.response.get("Error", {})
        return _resp(500, {
            "status": "ERROR",
            "error_code": err.get("Code", "Unknown"),
            "reason": err.get("Message", str(exc)),
            "source_env": src,
            "target_env": dst,
        })