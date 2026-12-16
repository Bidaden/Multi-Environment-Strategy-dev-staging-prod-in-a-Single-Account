@'
# Buổi 2: Quy chuẩn đặt Name và Tag

## 1. Naming Convention

- **Tiền tố dự án (`Project`):** `multienv`
- **Các giá trị `Environment`:** `dev`, `staging`, `prod`, `shared`
- **Cấu trúc chung:** `{project}-{env}-{service}-{purpose}`

| AWS Service | Quy tắc đặt tên | Ví dụ (`dev`) |
| :--- | :--- | :--- |
| **CloudFormation Stack** | `{project}-{env}-cfn-{purpose}` | `multienv-dev-cfn-workload` |
| **Amazon S3 Bucket** | `{project}-{env}-s3-{purpose}-{account_id}` | `multienv-dev-s3-config-<ACCOUNT_ID>` |
| **SSM Parameter Store** | `/{project}/{env}/{category}/{key}` | `/multienv/dev/app/version` |
| **AWS Lambda** | `{project}-{env}-lambda-{purpose}` | `multienv-shared-lambda-promoter` |
| **AWS Resource Groups** | `{project}-{env}-rg-{purpose}` | `multienv-dev-rg-all` |

---

## 2. Tagging Convention

Mọi tài nguyên được tạo ra đều bắt buộc gắn đủ **4 Tags** sau ngay trong template CloudFormation:

| Key | Value |
| :--- | :--- |
| `Project` | `multienv` |
| `Owner` | `24110150` |
| `Environment` | `dev` \| `staging` \| `prod` \| `shared` |
| `ManagedBy` | `CloudFormation` |
'@ | Out-File -FilePath docs/02-naming-and-tagging.md -Encoding utf8