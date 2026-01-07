$ErrorActionPreference = "Stop"

# Load .env file
Get-Content "$PSScriptRoot\.env" | ForEach-Object {
    if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }

    $name, $value = $_ -split '=', 2
    $value = $value.Trim('"')

    [System.Environment]::SetEnvironmentVariable($name, $value)
}

# STORE SSM PARAMETERS 
Write-Host "Storing SSM parameters..."
function Put-SSM($Name, $Value) {
    aws ssm put-parameter --name $Name --value $Value --type String --overwrite --region $env:REGION --profile $env:AWS_PROFILE
}

Put-SSM "/nokiacore/ecs/cluster" $env:CLUSTER
Put-SSM "/nokiacore/ecs/taskDefinition" "nokiacore-encoder-task"

Write-Host "Remember to create your own VPC and set subnet + SG manually in Parameter Store:"
Write-Host "/nokiacore/ecs/subnets"
Write-Host "/nokiacore/ecs/securityGroup"

# DEPLOY SERVERLESS
Write-Host "Deploying Serverless service..."
serverless deploy --stage dev --region $env:REGION --aws-profile $env:AWS_PROFILE

Write-Host "nokiacore-encoder deployed successfully"
