#!/bin/bash
# AutoApply Smoke Test Script
# Validates infrastructure health, Swagger docs, and a core business flow (Resume Upload -> Tailoring).

set -e

BASE_URL="http://localhost:8000"
GREEN='\03[0;32m'
RED='\03[0;31m'
NC='\03[0m' # No Color

echo "==========================================="
echo "AutoApply: Infrastructure Smoke Test"
echo "==========================================="

# 1. Wait for FastAPI to be healthy
echo "Waiting for FastAPI to become healthy..."
MAX_RETRIES=15
count=0
until curl -s "$BASE_URL/health" | grep -q '"status":"ok"'; do
  if [ $count -eq $MAX_RETRIES ]; then
    echo -e "${RED}FastAPI failed to become healthy in time.${NC}"
    curl -s "$BASE_URL/health" || true
    exit 1
  fi
  echo -n "."
  sleep 2
  ((count++))
done
echo -e "\n${GREEN}FastAPI is Healthy!${NC}"

# 2. Check Specific Infrastructure Endpoints
echo -e "\nChecking Infrastructure Health Endpoints:"
for endpoint in "db" "redis" "qdrant" "ollama"; do
    res=$(curl -s "$BASE_URL/health/$endpoint")
    if echo "$res" | grep -q '"status":"ok"'; then
        echo -e "  - $endpoint: ${GREEN}OK${NC}"
    else
        echo -e "  - $endpoint: ${RED}FAILED${NC} - $res"
        exit 1
    fi
done

# 3. Check OpenAPI / Docs
echo -e "\nChecking API Documentation:"
docs_status=$(curl -o /dev/null -s -w "%{http_code}\n" "$BASE_URL/docs")
if [ "$docs_status" -eq 200 ]; then
    echo -e "  - /docs: ${GREEN}OK${NC}"
else
    echo -e "  - /docs: ${RED}FAILED ($docs_status)${NC}"
    exit 1
fi

openapi_status=$(curl -o /dev/null -s -w "%{http_code}\n" "$BASE_URL/openapi.json")
if [ "$openapi_status" -eq 200 ]; then
    echo -e "  - /openapi.json: ${GREEN}OK${NC}"
else
    echo -e "  - /openapi.json: ${RED}FAILED ($openapi_status)${NC}"
    exit 1
fi

# 4. Business Flow Test
echo -e "\nTesting Core Business Flow (Resume Tailoring LLM Pipeline):"
response=$(curl -s -X POST "$BASE_URL/workflows/test-tailoring" \
     -H "Content-Type: application/json" \
     -d '{
           "resume_text": "I am a backend developer who writes Python and FastAPI.",
           "job_description": "We need a Python developer who knows FastAPI to build APIs."
         }')

if echo "$response" | grep -q '"status":"success"'; then
    echo -e "  - Resume Tailoring Workflow: ${GREEN}SUCCESS${NC}"
    echo "    Response: $(echo "$response" | grep -o '"metrics":{[^}]*}' || true)"
else
    echo -e "  - Resume Tailoring Workflow: ${RED}FAILED${NC}"
    echo "    Error: $response"
    exit 1
fi

echo "==========================================="
echo -e "${GREEN}ALL SMOKE TESTS PASSED!${NC}"
echo "==========================================="
