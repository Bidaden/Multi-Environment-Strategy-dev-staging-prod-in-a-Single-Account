param(
    [string]$AccountId = "053276050527",
    [string]$Region = "us-east-1",
    [string]$ProjectName = "multienv",
    [switch]$ConfirmDelete
)

$ErrorActionPreference = "Stop"
$env:AWS_PAGER = ""

Write-Host "=== SAFE CLEANUP SCRIPT: $ProjectName ($Region | Account: $AccountId) ===" -ForegroundColor Yellow
Write-Host "CANH BAO: CHI chay script nay SAU KHI da bao ve & cham diem xong!" -ForegroundColor Red
Write-Host "Script se XOA:" -ForegroundColor Yellow
Write-Host "  - 4 CloudFormation stacks: $ProjectName-{shared-cfn-promoter,prod-cfn-workload,staging-cfn-workload,dev-cfn-workload}"
Write-Host "  - Bang DynamoDB $ProjectName-shared-ddb-audit (tu xoa theo stack shared)"
Write-Host "  - Tat ca objects, Versions & DeleteMarkers trong 3 config buckets + artifact bucket"
Write-Host "Script KHONG DUNG TOI:" -ForegroundColor Green
Write-Host "  - Stack mac dinh Learner Lab (c240753a6036346l18962538t1w053276050527) va LabRole"

if (-not $ConfirmDelete) {
    $ans = Read-Host "`nGo chinh xac 'DELETE' de xac nhan xoa (hoac Enter de huy)"
    if ($ans -ne "DELETE") {
        Write-Host "Da huy cleanup. Khong co tai nguyen nao bi xoa." -ForegroundColor Green
        exit 0
    }
}

function Clear-S3BucketVersions {
    param([string]$BucketName)

    $exists = aws s3api head-bucket --bucket $BucketName --region $Region 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Bo qua bucket khong ton tai: $BucketName" -ForegroundColor DarkGray
        return
    }

    Write-Host "`nDang lam rong bucket: $BucketName ..." -ForegroundColor Cyan
    $utf8 = New-Object System.Text.UTF8Encoding($false)

    while ($true) {
        $resp = aws s3api list-object-versions --bucket $BucketName --region $Region --output json | ConvertFrom-Json
        $toDelete = @()

        if ($resp.Versions) {
            foreach ($v in $resp.Versions) {
                $toDelete += @{ Key = $v.Key; VersionId = $v.VersionId }
            }
        }
        if ($resp.DeleteMarkers) {
            foreach ($m in $resp.DeleteMarkers) {
                $toDelete += @{ Key = $m.Key; VersionId = $m.VersionId }
            }
        }

        if ($toDelete.Count -eq 0) {
            break
        }

        $batch = @{ Objects = $toDelete; Quiet = $true } | ConvertTo-Json -Depth 4 -Compress
        $tmpFile = Join-Path $PWD "tmp-delete-batch.json"
        [System.IO.File]::WriteAllText($tmpFile, $batch, $utf8)
        aws s3api delete-objects --bucket $BucketName --delete "file://$tmpFile" --region $Region | Out-Null
        Remove-Item $tmpFile -ErrorAction SilentlyContinue
        Write-Host "  Da xoa $($toDelete.Count) versions/delete-markers."
    }

    aws s3 rm "s3://$BucketName" --recursive --region $Region | Out-Null
    Write-Host "Da lam rong xong: $BucketName" -ForegroundColor Green
}

# 1. Lam rong 3 config buckets (CloudFormation se tu xoa bucket khi delete-stack)
$configBuckets = @(
    "$ProjectName-dev-s3-config-$AccountId",
    "$ProjectName-staging-s3-config-$AccountId",
    "$ProjectName-prod-s3-config-$AccountId"
)
foreach ($b in $configBuckets) {
    Clear-S3BucketVersions -BucketName $b
}

# 2. Xoa theo thu tu nguoc (shared truoc, sau do prod -> staging -> dev)
#    DynamoDB AuditTable (DeletionProtectionEnabled=false) se tu xoa cung stack shared.
$stacks = @(
    "$ProjectName-shared-cfn-promoter",
    "$ProjectName-prod-cfn-workload",
    "$ProjectName-staging-cfn-workload",
    "$ProjectName-dev-cfn-workload"
)
foreach ($s in $stacks) {
    Write-Host "`nDang xoa stack: $s ..." -ForegroundColor Cyan
    aws cloudformation delete-stack --stack-name $s --region $Region
    aws cloudformation wait stack-delete-complete --stack-name $s --region $Region
    Write-Host "Da xoa stack: $s" -ForegroundColor Green
}

# 3. Lam rong & xoa bucket artifact (tao bang CLI, khong nam trong stack)
$artifactBucket = "$ProjectName-shared-s3-artifacts-$AccountId"
Clear-S3BucketVersions -BucketName $artifactBucket
aws s3api head-bucket --bucket $artifactBucket --region $Region 2>$null
if ($LASTEXITCODE -eq 0) {
    aws s3api delete-bucket --bucket $artifactBucket --region $Region
    Write-Host "Da xoa artifact bucket: $artifactBucket" -ForegroundColor Green
}

Write-Host "`n=== HOAN TAT CLEANUP ===" -ForegroundColor Green
Write-Host "Xac minh chi con stack mac dinh cua Learner Lab:"
aws cloudformation list-stacks --stack-status-filter CREATE_COMPLETE UPDATE_COMPLETE --region $Region --query "StackSummaries[].StackName" --output table
