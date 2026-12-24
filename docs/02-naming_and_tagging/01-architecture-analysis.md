@'
# Buổi 1: Phân tích dịch vụ & Ràng buộc AWS Learner Lab

- **Region cố định:** `us-east-1`
- **IAM Execution Role:** `LabRole` (ràng buộc của Learner Lab: không được tạo IAM User/Role mới)
- **Các môi trường triển khai:** `dev`, `staging`, `prod` (cùng nhóm `shared` cho hệ thống điều phối trung gian)
- **Bộ 5 dịch vụ cốt lõi:** CloudFormation, SSM Parameter Store, S3, Lambda, AWS Resource Groups.
- **Giải pháp tách biệt môi trường 4 lớp:**
  1. CloudFormation Parameters & Stacks độc lập (`dev` / `staging` / `prod`).
  2. Naming Convention & SSM Parameter Hierarchy (`/project/{env}/...`).
  3. Tagging Strategy & AWS Resource Groups.
  4. S3 Bucket Policy & Lambda Guardrails chống ghi chéo môi trường.
'@ | Out-File -FilePath docs/01-architecture-analysis.md -Encoding utf8