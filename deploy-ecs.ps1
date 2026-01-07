$ErrorActionPreference = "Stop"

# Load .env file
Get-Content "$PSScriptRoot\.env" | ForEach-Object {
    if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }

    $name, $value = $_ -split '=', 2
    $value = $value.Trim('"')

    [System.Environment]::SetEnvironmentVariable($name, $value)
}

# GET ACCOUNT ID
$ACCOUNT_ID = aws sts get-caller-identity --profile $env:AWS_PROFILE --query Account --output text
Write-Host "Using AWS account $ACCOUNT_ID"

$ECR_URI = "$ACCOUNT_ID.dkr.ecr.$env:REGION.amazonaws.com/$env:ECR_REPO"

# CREATE ECR (IF NOT EXISTS)
cmd /c "aws ecr describe-repositories --repository-names $env:ECR_REPO --region $env:REGION --profile $env:AWS_PROFILE >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ECR repository not found. Creating..."
    aws ecr create-repository --repository-name $env:ECR_REPO --region $env:REGION --profile $env:AWS_PROFILE
} else {
    Write-Host "ECR repository already exists"
}

# DOCKER LOGIN
aws ecr get-login-password --region $env:REGION --profile $env:AWS_PROFILE | docker login --username AWS --password-stdin $ECR_URI

# BUILD & PUSH IMAGE
Write-Host "Building FFmpeg container..."
docker build -t "${env:ECR_REPO}:latest" .
docker tag "${env:ECR_REPO}:latest" "${ECR_URI}:latest"
docker push "${ECR_URI}:latest"

# CREATE ECS CLUSTER (IF NOT EXISTS)
cmd /c "aws ecs describe-clusters --clusters $env:CLUSTER --region $env:REGION --profile $env:AWS_PROFILE >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Creating ECS cluster..."
    cmd /c "aws ecs create-cluster --cluster-name $env:CLUSTER --region $env:REGION --profile $env:AWS_PROFILE >nul 2>&1"
} else {
    Write-Host "ECS cluster already exists"
}

# CREATE CLOUDWATCH LOG GROUP
cmd /c "aws logs describe-log-groups --log-group-name-prefix $env:LOG_GROUP --region $env:REGION --profile $env:AWS_PROFILE >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Creating CloudWatch log group..."
    cmd /c "aws logs create-log-group --log-group-name $env:LOG_GROUP --region $env:REGION --profile $env:AWS_PROFILE >nul 2>&1"
} else {
    Write-Host "CloudWatch log group already exists"
}

# REGISTER TASK DEFINITION
Write-Host "Registering ECS task definition..."
aws ecs register-task-definition --cli-input-yaml file://task-def.yml --region $env:REGION --profile $env:AWS_PROFILE

Write-Host "nokiacore-encoder task deployed successfully"
