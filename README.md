# Multi-Environment Strategy (`dev` / `staging` / `prod`) in a Single AWS Account

Đồ án môn **Cloud Computing (Đợt 2 – HK1 2026–2027)** — xây dựng chiến lược cô lập đa môi trường trên **một tài khoản AWS duy nhất** trong ràng buộc của **AWS Academy Learner Lab** (`us-east-1`, chỉ tái sử dụng `LabRole`, không tạo IAM Role/User mới).

- **Sinh viên:** Phan Anh Vũ — MSSV `24110150`
- **AWS Account:** `053276050527` | **Region:** `us-east-1`
- **Repository:** `https://github.com/Bidaden/Multi-Environment-Strategy-dev-staging-prod-in-a-Single-Account`

---

## 1. Kiến trúc hệ thống

```mermaid
flowchart LR
    subgraph Account["AWS Account 053276050527 (us-east-1 - Learner Lab)"]
        direction LR

        subgraph Shared["Lớp Shared (multienv-shared-cfn-promoter)"]
            Role["IAM: LabRole (có sẵn)"]
            Art["S3 Artifacts: multienv-shared-s3-artifacts-..."]
            Promoter["Lambda: multienv-shared-lambda-promoter (Python 3.12, 256MB)"]
            DDB["DynamoDB: multienv-shared-ddb-audit (PAY_PER_REQUEST)"]
            CW["CloudWatch Logs (Retention: 7 ngày)"]
            RGS["RG: multienv-shared-rg-all (5 tài nguyên)"]
            Role -.-> Promoter
            Art -.->|"promoter-v4-1.zip"| Promoter
            Promoter -->|"put_item (200/403/500)"| DDB
            Promoter --> CW
        end

        subgraph Dev["DEV (multienv-dev-cfn-workload)"]
            S3D["S3: multienv-dev-s3-config-..."]
            SSMD["SSM: /multienv/dev/... (STANDARD_NON_PROD)"]
            RGD["RG: multienv-dev-rg-all"]
        end

        subgraph Staging["STAGING (multienv-staging-cfn-workload)"]
            S3S["S3: multienv-staging-s3-config-..."]
            SSMS["SSM: /multienv/staging/... (STANDARD_NON_PROD)"]
            RGS2["RG: multienv-staging-rg-all"]
        end

        subgraph Prod["PROD (multienv-prod-cfn-workload)"]
            S3P["S3: multienv-prod-s3-config-... (Versioning Enabled)"]
            SSMP["SSM: /multienv/prod/... (STRICT_PROD)"]
            RGP["RG: multienv-prod-rg-all (6 tài nguyên)"]
        end

        S3D -.->|"Copy nguồn"| Promoter
        Promoter -->|"1. Hợp lệ (dev -> staging)"| S3S
        Promoter --> SSMS
        Promoter -->|"2. Hợp lệ (staging -> prod)"| S3P
        Promoter --> SSMP
        S3D x--x|"403 BLOCKED_BY_GUARDRAIL"| S3P
    end
```

### Dịch vụ AWS sử dụng
- **AWS CloudFormation:** 1 template tham số hóa (`templates/workload-env.yaml`) sinh ra 3 stack độc lập (`dev`, `staging`, `prod`) và 1 stack `shared` (`templates/shared-promoter.yaml`).
- **Amazon S3 + Bucket Policy:** Cô lập dữ liệu theo bucket từng môi trường; bật `PublicAccessBlock` (4 cờ), mã hóa mặc định `SSE-S3 (AES256)`, bật `Versioning` riêng cho `prod`, và 2 luật `Deny` (`DenyInsecureTransport`, `DenyCrossEnvironmentPrefixUpload`).
- **AWS SSM Parameter Store:** Phân cấp cấu hình 9 tham số `/multienv/{env}/{app/version|s3/config-bucket|meta/mode}`.
- **AWS Lambda (Python 3.12, `boto3`):** Đẩy cấu hình tuần tự `dev -> staging -> prod` từ S3 `.zip`, đọc `version` động từ SSM nguồn, chặn nhảy cóc/đi ngược (`403 BLOCKED_BY_GUARDRAIL`), chặn Path Traversal & sai kiểu `dry_run` (`400 REJECTED`).
- **Amazon DynamoDB (Module 5):** Bảng `multienv-shared-ddb-audit` (`PAY_PER_REQUEST`, `SSESpecification: true`, `DeletionProtectionEnabled: false`) lưu lịch sử audit **không bị ghi đè** với Partition Key `target_env` (`S`) và Sort Key `audit_sk = timestamp_utc#request_id` (`S`).
- **Amazon CloudWatch Logs & AWS Resource Groups:** Lưu log JSON (`RetentionInDays: 7`) và gom tài nguyên tự động theo `Project=multienv` + `Environment={env}` (`AWS::AllSupported`).

---

## 2. Cấu trúc thư mục

```text
.
├── docs/
│   ├── 02-naming_and_tagging/
│   │   ├── 01-architecture-analysis.md   # Phân tích 5 dịch vụ & ràng buộc Learner Lab
│   │   └── 02-naming_and_tagging.md      # Quy ước đặt tên & gắn thẻ
│   └── evidence/
│       └── week4/                        # Ảnh minh chứng Change Set, UPDATE_COMPLETE & DynamoDB
├── lambda/
│   └── promoter.py                       # Mã nguồn Lambda Promoter (tích hợp DynamoDB Audit)
├── scripts/
│   └── cleanup.ps1                       # Script dọn dẹp an toàn (chỉ chạy sau khi bảo vệ)
├── templates/
│   ├── workload-env.yaml                 # Template tham số hóa cho dev / staging / prod
│   └── shared-promoter.yaml              # Template lớp shared (Lambda, DynamoDB, Logs, RG)
└── README.md
```

---

## 3. Quy ước Naming & Tagging

| AWS Service | Quy tắc đặt tên | Ví dụ |
| :--- | :--- | :--- |
| CloudFormation Stack | `{project}-{env}-cfn-{purpose}` | `multienv-prod-cfn-workload`, `multienv-shared-cfn-promoter` |
| Amazon S3 Bucket | `{project}-{env}-s3-{purpose}-{account_id}` | `multienv-prod-s3-config-053276050527` |
| SSM Parameter Store | `/{project}/{env}/{category}/{key}` | `/multienv/prod/app/version` |
| AWS Lambda | `{project}-{env}-lambda-{purpose}` | `multienv-shared-lambda-promoter` |
| Amazon DynamoDB | `{project}-{env}-ddb-{purpose}` | `multienv-shared-ddb-audit` |
| AWS Resource Groups | `{project}-{env}-rg-{purpose}` | `multienv-shared-rg-all` |

**4 Tags bắt buộc trên mọi tài nguyên:** `Project=multienv`, `Owner=24110150`, `Environment={dev|staging|prod|shared}`, `ManagedBy=CloudFormation`.

---

## 4. Shared Responsibility & Giải trình `LabRole`

- **AWS quản lý:** Hạ tầng vật lý, tính sẵn sàng và bảo mật nền của S3, SSM, Lambda, DynamoDB, CloudWatch Logs, CloudFormation.
- **Sinh viên quản lý:** Template IaC, S3 Bucket Policy (`Deny` HTTP & ghi chéo prefix), phân cấp SSM, Tagging, logic kiểm soát trong `promoter.py`, và kiểm thử/giám sát.
- **Least Privilege lý thuyết vs `LabRole`:** Trong môi trường production sẽ tách IAM Execution Role riêng chỉ cấp `s3:GetObject` (bucket nguồn), `s3:PutObject` (prefix đích), `ssm:GetParameter`/`PutParameter` theo ARN từng môi trường và `dynamodb:PutItem` trên bảng audit. Do AWS Academy Learner Lab không cho tạo IAM Role/User mới, hệ thống tái sử dụng `LabRole` và bù trừ phòng thủ bằng **S3 Bucket Policy + Guardrail trong code Lambda + Audit trên DynamoDB**.

---

## 5. Hướng dẫn triển khai & Kiểm thử (PowerShell)

### 5.1 Triển khai 3 môi trường workload (Tuần 2)
```powershell
$region = "us-east-1"
foreach ($env in @("dev", "staging", "prod")) {
  aws cloudformation deploy `
    --stack-name "multienv-$env-cfn-workload" `
    --template-file templates/workload-env.yaml `
    --parameter-overrides Environment=$env AppVersion=1.0.0 `
    --region $region
}
```

### 5.2 Triển khai lớp Shared + DynamoDB bằng Change Set (Tuần 3–4)
```powershell
$acc    = "053276050527"
$region = "us-east-1"
$artBkt = "multienv-shared-s3-artifacts-$acc"
$zipKey = "shared/promoter-v4-1.zip"

# Tạo bucket artifact (1 lần đầu) + chặn public + gắn 4 tag
aws s3api create-bucket --bucket $artBkt --region $region
aws s3api put-public-access-block --bucket $artBkt --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true" --region $region
aws s3api put-bucket-tagging --bucket $artBkt --tagging "TagSet=[{Key=Project,Value=multienv},{Key=Owner,Value=24110150},{Key=Environment,Value=shared},{Key=ManagedBy,Value=CloudFormation}]" --region $region

# Đóng gói & upload zip (chuyển từ inline ZipFile do code đạt 5.343 ký tự > trần 4.096 byte)
python -m py_compile lambda/promoter.py
Compress-Archive -Path lambda/promoter.py -DestinationPath promoter-v4-1.zip -Force
aws s3 cp promoter-v4-1.zip "s3://$artBkt/$zipKey" --region $region
Remove-Item promoter-v4-1.zip

# Xem trước Change Set trước khi Execute
aws cloudformation deploy `
  --stack-name multienv-shared-cfn-promoter `
  --template-file templates/shared-promoter.yaml `
  --parameter-overrides CodeS3Bucket=$artBkt CodeS3Key=$zipKey `
  --no-execute-changeset `
  --region $region
```

### 5.3 Kiểm thử End-to-End & Rollback S3 Versioning
- **Kết quả kiểm thử bản `1.2.0` (01/01/2027):**
  - `dry_run: "yes"` → `400 REJECTED`
  - `config_file: "../secret.txt"` → `400 REJECTED`
  - `dev -> prod` → `403 BLOCKED_BY_GUARDRAIL` (`audit_status: "OK"`)
  - `prod -> dev` → `403 BLOCKED_BY_GUARDRAIL` (`audit_status: "OK"`)
  - `dry_run: "true"` → `200 DRY_RUN_OK` (`audit_status: "SKIPPED_DRY_RUN"`, không ghi DynamoDB)
  - `dev -> staging` (`dry_run: "false"`) → `200 PROMOTED` `1.2.0` (`audit_status: "OK"`)
  - `staging -> prod` → `200 PROMOTED` `1.2.0` (`STRICT_PROD`, `audit_status: "OK"`)
  - Ghi chéo `dev/test-cross.txt` vào bucket `prod` → `AccessDenied`
- **Lưu ý Rollback:** Rollback thủ công bằng `aws s3api copy-object --copy-source ...?versionId=...` + `aws ssm put-parameter` không đi qua Lambda Promoter nên DynamoDB & `promotion-audit.json` không tự sinh bản ghi `ROLLBACK`.

### 5.4 Dọn dẹp tài nguyên (CHỈ chạy sau khi bảo vệ xong!)
> **Cảnh báo:** Không chạy script này trước buổi bảo vệ / vấn đáp. Giữ nguyên stack mặc định của Learner Lab (`c240753a6036346l18962538t1w053276050527`).

```powershell
.\scripts\cleanup.ps1
```

---

## 6. Lịch sử commit chính trên `main`

| Commit | Nội dung |
| :--- | :--- |
| `1379b63` | Initial commit |
| `22e83ed` | Thêm `templates/workload-env.yaml` (dev/staging/prod) |
| `0ea7dce` | Thêm tài liệu phân tích & quy chuẩn trong `docs/02-naming_and_tagging/` |
| `547090b` | Thêm `lambda/promoter.py` & `templates/shared-promoter.yaml` |
| `89691a2` | Tích hợp DynamoDB Audit Trail, chuyển deploy S3 `.zip`, lưu ảnh Change Set |
