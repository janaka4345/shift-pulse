<#
.SYNOPSIS
    Syncs external ShiftPulse AWS dev secrets from infrastructure/aws-dev/.env
    directly into AWS SSM Parameter Store (/shiftpulse/dev/*, SecureString, Standard tier).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/sync-ssm-dev.ps1
#>
[CmdletBinding()]
param(
    [string]$EnvFile = "infrastructure/aws-dev/.env",
    [string]$Region = "ap-south-1",
    [string]$Prefix = "/shiftpulse/dev"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $EnvFile)) {
    throw "Env file not found at '$EnvFile'. Copy infrastructure/aws-dev/.env.example to $EnvFile and fill in your credentials."
}

$values = @{}
foreach ($rawLine in Get-Content -LiteralPath $EnvFile) {
    $line = $rawLine.Trim()
    if ([string]::IsNullOrWhiteSpace($line) -or $line.StartsWith("#")) {
        continue
    }
    $eqIndex = $line.IndexOf("=")
    if ($eqIndex -lt 1) {
        continue
    }
    $key = $line.Substring(0, $eqIndex).Trim()
    $val = $line.Substring($eqIndex + 1).Trim()
    if (($val.StartsWith('"') -and $val.EndsWith('"')) -or ($val.StartsWith("'") -and $val.EndsWith("'"))) {
        $val = $val.Substring(1, $val.Length - 2)
    }
    $values[$key] = $val
}

$requiredWorkos = @("WORKOS_API_KEY", "WORKOS_CLIENT_ID", "WORKOS_ISSUER", "WORKOS_AUDIENCE")
foreach ($req in $requiredWorkos) {
    if (-not $values.ContainsKey($req) -or [string]::IsNullOrWhiteSpace($values[$req]) -or $values[$req] -like "*replace-with-*") {
        throw "Required WorkOS parameter '$req' is missing or still a placeholder in $EnvFile."
    }
}

$hasLangfuse = (
    $values.ContainsKey("LANGFUSE_PUBLIC_KEY") -and
    $values.ContainsKey("LANGFUSE_SECRET_KEY") -and
    -not [string]::IsNullOrWhiteSpace($values["LANGFUSE_PUBLIC_KEY"]) -and
    -not [string]::IsNullOrWhiteSpace($values["LANGFUSE_SECRET_KEY"]) -and
    ($values["LANGFUSE_PUBLIC_KEY"] -notlike "*replace-with-*") -and
    ($values["LANGFUSE_SECRET_KEY"] -notlike "*replace-with-*")
)

$values["LANGFUSE_ENABLED"] = if ($hasLangfuse) { "true" } else { "false" }

$synced = 0
foreach ($entry in $values.GetEnumerator()) {
    $key = $entry.Key
    $val = $entry.Value
    if ([string]::IsNullOrWhiteSpace($val) -or $val -like "*replace-with-*") {
        Write-Host "Skipping placeholder/empty key: $key"
        continue
    }
    $paramName = "$Prefix/$key"
    aws ssm put-parameter `
        --region $Region `
        --name $paramName `
        --value $val `
        --type SecureString `
        --tier Standard `
        --overwrite `
        --description "ShiftPulse dev runtime config ($key)" | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to write SSM parameter $paramName"
    }
    Write-Host "Synced $paramName (SecureString, Standard)"
    $synced++
}

Write-Host ""
Write-Host "Successfully synced $synced parameter(s) to SSM Parameter Store under $Prefix/ in $Region (LANGFUSE_ENABLED=$($values['LANGFUSE_ENABLED']))."
