import json
import os
from datetime import datetime, timezone
import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")
ssm = boto3.client("ssm")
dynamodb = boto3.resource("dynamodb")

PROJECT_NAME = os.environ.get("PROJECT_NAME", "multienv")
AUDIT_TABLE_NAME = os.environ.get("AUDIT_TABLE_NAME", "")
ALLOWED = {("dev", "staging"), ("staging", "prod")}


def _now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _parse_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str) and val.strip().lower() in ("true", "false"):
        return val.strip().lower() == "true"
    raise ValueError("dry_run must be a boolean")


def _log_audit(http_code, body, req_id):
    if not AUDIT_TABLE_NAME:
        return "SKIPPED_NO_TABLE"
    ts = body.get("timestamp_utc") or _now_utc()
    item = {
        "target_env": body.get("target_env") or "INVALID",
        "audit_sk": f"{ts}#{req_id}",
        "timestamp_utc": ts,
        "request_id": req_id,
        "http_status": http_code,
        "status": body.get("status", "UNKNOWN"),
        "source_env": body.get("source_env") or "INVALID",
    }
    for k in ("project", "target_mode", "promoted_version", "source_s3", "target_s3", "reason", "error_code"):
        if body.get(k) is not None:
            item[k] = str(body[k])
    try:
        dynamodb.Table(AUDIT_TABLE_NAME).put_item(Item=item)
        return "OK"
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        print(json.dumps({"event": "AUDIT_WRITE_FAILED", "error_code": code, "message": str(exc)}))
        return f"FAILED:{code}"


def _resp(code, body, req_id=None, audit=False):
    if audit and req_id:
        body["audit_status"] = _log_audit(code, body, req_id)
    print(json.dumps(body, ensure_ascii=False))
    return {"statusCode": code, "body": json.dumps(body, ensure_ascii=False)}


def _param(name):
    return ssm.get_parameter(Name=name)["Parameter"]["Value"]


def lambda_handler(event, context):
    if not isinstance(event, dict):
        return _resp(400, {"status": "REJECTED", "reason": "Event must be a JSON object"})

    req_id = getattr(context, "aws_request_id", "local")
    src = str(event.get("source_env", "")).strip().lower()
    dst = str(event.get("target_env", "")).strip().lower()
    raw_cfg = event.get("config_file", "config.txt")
    cfg = str(raw_cfg if raw_cfg is not None else "").strip()

    try:
        dry = _parse_bool(event.get("dry_run", False))
    except ValueError as exc:
        return _resp(400, {"status": "REJECTED", "source_env": src, "target_env": dst, "reason": str(exc)})

    if not src or not dst:
        return _resp(400, {"status": "REJECTED", "source_env": src, "target_env": dst, "reason": "Missing source_env or target_env"})

    if (src, dst) not in ALLOWED:
        return _resp(403, {
            "status": "BLOCKED_BY_GUARDRAIL",
            "project": PROJECT_NAME,
            "source_env": src,
            "target_env": dst,
            "timestamp_utc": _now_utc(),
            "request_id": req_id,
            "reason": f"{src}->{dst} denied; allowed: dev->staging, staging->prod",
        }, req_id=req_id, audit=True)

    if not cfg or "/" in cfg or "\\" in cfg or ".." in cfg:
        return _resp(400, {"status": "REJECTED", "source_env": src, "target_env": dst, "reason": "Invalid config_file name"})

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
            "timestamp_utc": _now_utc(),
            "request_id": req_id,
        }

        if dry:
            res["audit_status"] = "SKIPPED_DRY_RUN"
            return _resp(200, res)

        s3.copy_object(Bucket=db, Key=dk, CopySource={"Bucket": sb, "Key": sk}, MetadataDirective="COPY")
        s3.put_object(
            Bucket=db,
            Key=f"{dst}/promotion-audit.json",
            Body=json.dumps(res, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        ssm.put_parameter(Name=f"/{PROJECT_NAME}/{dst}/app/version", Value=ver, Type="String", Overwrite=True)
        return _resp(200, res, req_id=req_id, audit=True)

    except ClientError as exc:
        err = exc.response.get("Error", {})
        return _resp(500, {
            "status": "ERROR",
            "project": PROJECT_NAME,
            "error_code": err.get("Code", "Unknown"),
            "reason": err.get("Message", str(exc)),
            "source_env": src,
            "target_env": dst,
            "timestamp_utc": _now_utc(),
            "request_id": req_id,
        }, req_id=req_id, audit=True)
