# AutoApply Smoke Test Script (PowerShell)
# Validates infrastructure health, Swagger docs, and a core business flow.

$ErrorActionPreference = "Stop"
$BASE_URL = "http://localhost:8000"

Write-Host "===========================================" -ForegroundColor Cyan
Write-Host "AutoApply: Infrastructure Smoke Test" -ForegroundColor Cyan
Write-Host "===========================================" -ForegroundColor Cyan

# 1. Wait for FastAPI to be healthy
Write-Host "Waiting for FastAPI to become healthy..."
$MAX_RETRIES = 15
$count = 0
$isHealthy = $false

while ($count -lt $MAX_RETRIES) {
    try {
        $response = Invoke-RestMethod -Uri "$BASE_URL/health" -Method Get -ErrorAction Stop
        if ($response.status -eq "ok") {
            $isHealthy = $true
            break
        }
    }
    catch {
        # Ignore errors and keep retrying
    }
    
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 2
    $count++
}

if (-not $isHealthy) {
    Write-Host "`nFastAPI failed to become healthy in time." -ForegroundColor Red
    exit 1
}
Write-Host "`nFastAPI is Healthy!" -ForegroundColor Green

# 2. Check Specific Infrastructure Endpoints
Write-Host "`nChecking Infrastructure Health Endpoints:"
$endpoints = @("db", "redis", "qdrant", "ollama")

foreach ($endpoint in $endpoints) {
    try {
        $res = Invoke-RestMethod -Uri "$BASE_URL/health/$endpoint" -Method Get
        if ($res.status -eq "ok") {
            Write-Host "  - $($endpoint): OK" -ForegroundColor Green
        }
        else {
            Write-Host "  - $($endpoint): FAILED - $($res | ConvertTo-Json -Compress)" -ForegroundColor Red
            exit 1
        }
    }
    catch {
        Write-Host "  - $($endpoint): FAILED - $_" -ForegroundColor Red
        exit 1
    }
}

# 3. Check OpenAPI / Docs
Write-Host "`nChecking API Documentation:"
try {
    $docs = Invoke-WebRequest -Uri "$BASE_URL/docs" -Method Get -UseBasicParsing
    if ($docs.StatusCode -eq 200) {
        Write-Host "  - /docs: OK" -ForegroundColor Green
    }
}
catch {
    Write-Host "  - /docs: FAILED ($($_.Exception.Response.StatusCode))" -ForegroundColor Red
    exit 1
}

try {
    $openapi = Invoke-WebRequest -Uri "$BASE_URL/openapi.json" -Method Get -UseBasicParsing
    if ($openapi.StatusCode -eq 200) {
        Write-Host "  - /openapi.json: OK" -ForegroundColor Green
    }
}
catch {
    Write-Host "  - /openapi.json: FAILED ($($_.Exception.Response.StatusCode))" -ForegroundColor Red
    exit 1
}

# 4. Business Flow Test
Write-Host "`nTesting Core Business Flow (Resume Tailoring LLM Pipeline):"
$payload = @{
    resume_text     = "I am a backend developer who writes Python and FastAPI."
    job_description = "We need a Python developer who knows FastAPI to build APIs."
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod -Uri "$BASE_URL/workflows/test-tailoring" -Method Post -Body $payload -ContentType "application/json"
    if ($response.status -eq "success") {
        Write-Host "  - Resume Tailoring Workflow: SUCCESS" -ForegroundColor Green
        Write-Host "    Response: $($response.metrics | ConvertTo-Json -Compress)"
    }
    else {
        Write-Host "  - Resume Tailoring Workflow: FAILED" -ForegroundColor Red
        Write-Host "    Error: $($response | ConvertTo-Json -Compress)"
        exit 1
    }
}
catch {
    Write-Host "  - Resume Tailoring Workflow: FAILED - $_" -ForegroundColor Red
    exit 1
}

Write-Host "===========================================" -ForegroundColor Cyan
Write-Host "ALL SMOKE TESTS PASSED!" -ForegroundColor Green
Write-Host "===========================================" -ForegroundColor Cyan
