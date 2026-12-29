#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

RG_NAME="${RG_NAME:-rg-cloverleaf-cw2}"
PYTHON_BIN="${PYTHON_BIN:-$REPO_ROOT/.venv/bin/python}"

echo "=== [1/8] Checking Azure CLI Login & Ulster University Allowed Regions Policy ==="
if ! az account show >/dev/null 2>&1; then
  echo "Not logged in to Azure CLI yet. Launching browser login..."
  az login >/dev/null
fi

# Always prefer the "Azure for Students" subscription when multiple university subscriptions exist
if az account list --query "[?name=='Azure for Students'].id | [0]" -o tsv 2>/dev/null | grep -q .; then
  STUDENT_SUB="$(az account list --query "[?name=='Azure for Students'].id | [0]" -o tsv)"
  az account set --subscription "$STUDENT_SUB"
fi

SUB_ID="$(az account show --query id -o tsv)"
SUB_NAME="$(az account show --query name -o tsv)"
echo "Active Subscription: $SUB_NAME ($SUB_ID)"

# Discover Allowed locations policy if assigned on the student subscription
ALLOWED_JSON="$(az policy assignment list --query "[].parameters.listOfAllowedLocations.value" -o json 2>/dev/null || echo '[]')"
LOCATION="$("$PYTHON_BIN" - "$ALLOWED_JSON" <<'PY'
import json, sys
raw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else []
allowed = set()
for item in raw:
    if isinstance(item, list):
        for loc in item:
            if isinstance(loc, str):
                allowed.add(loc.lower().replace(" ", ""))
preferred = [
    "uksouth",
    "norwayeast",
    "francecentral",
    "switzerlandnorth",
    "polandcentral",
    "northeurope",
    "westeurope",
    "spaincentral",
    "italynorth",
    "germanywestcentral",
    "ukwest",
]
if allowed:
    for p in preferred:
        if p in allowed:
            print(p)
            sys.exit(0)
    print(sorted(allowed)[0])
else:
    print("uksouth")
PY
)"
echo "Selected Policy-Compliant Region: $LOCATION"

# Derive deterministic short suffix from subscription ID so re-runs are idempotent
SUFFIX="$("$PYTHON_BIN" - "$SUB_ID" <<'PY'
import hashlib, sys
print(hashlib.sha1(sys.argv[1].encode("utf-8")).hexdigest()[:8])
PY
)"

STORAGE_NAME="stcloverleaf${SUFFIX}"
COSMOS_NAME="cosmos-cloverleaf-${SUFFIX}"
TRANSLATOR_NAME="tr-cloverleaf-${SUFFIX}"
FUNC_NAME="func-cloverleaf-${SUFFIX}"

echo "Resource Names:"
echo "  Resource Group : $RG_NAME ($LOCATION)"
echo "  Storage Account: $STORAGE_NAME"
echo "  Cosmos DB      : $COSMOS_NAME"
echo "  AI Translator  : $TRANSLATOR_NAME"
echo "  Function App   : $FUNC_NAME"

# Ensure required resource providers are registered on student subscription
for ns in Microsoft.Storage Microsoft.DocumentDB Microsoft.Logic Microsoft.Web Microsoft.CognitiveServices; do
  STATE="$(az provider show --namespace "$ns" --query registrationState -o tsv 2>/dev/null || echo 'NotRegistered')"
  if [ "$STATE" != "Registered" ]; then
    echo "Registering Azure resource provider $ns..."
    az provider register --namespace "$ns" --wait
  fi
done

echo "=== [2/8] Creating Resource Group & Storage Account (\$web + private /site-media + 30d Lifecycle) ==="
az group create --name "$RG_NAME" --location "$LOCATION" -o none

if ! az storage account show --name "$STORAGE_NAME" --resource-group "$RG_NAME" >/dev/null 2>&1; then
  az storage account create \
    --name "$STORAGE_NAME" \
    --resource-group "$RG_NAME" \
    --location "$LOCATION" \
    --sku Standard_LRS \
    --kind StorageV2 \
    --allow-blob-public-access false \
    --https-only true \
    --min-tls-version TLS1_2 \
    -o none
fi

STORAGE_KEY="$(az storage account keys list --account-name "$STORAGE_NAME" --resource-group "$RG_NAME" --query '[0].value' -o tsv)"

az storage blob service-properties update \
  --account-name "$STORAGE_NAME" \
  --account-key "$STORAGE_KEY" \
  --static-website true \
  --index-document index.html \
  --404-document index.html \
  -o none

az storage container create \
  --name site-media \
  --account-name "$STORAGE_NAME" \
  --account-key "$STORAGE_KEY" \
  --public-access off \
  -o none

az storage cors clear --services b --account-name "$STORAGE_NAME" --account-key "$STORAGE_KEY" -o none || true
az storage cors add \
  --services b \
  --methods GET HEAD OPTIONS \
  --origins "*" \
  --allowed-headers "*" \
  --exposed-headers "*" \
  --max-age 3600 \
  --account-name "$STORAGE_NAME" \
  --account-key "$STORAGE_KEY" \
  -o none

az storage account management-policy create \
  --account-name "$STORAGE_NAME" \
  --resource-group "$RG_NAME" \
  --policy "@$REPO_ROOT/infra/lifecycle-policy.json" \
  -o none

STATIC_WEB_URL="$(az storage account show --name "$STORAGE_NAME" --resource-group "$RG_NAME" --query 'primaryEndpoints.web' -o tsv)"
BLOB_ENDPOINT="$(az storage account show --name "$STORAGE_NAME" --resource-group "$RG_NAME" --query 'primaryEndpoints.blob' -o tsv)"
BLOB_CONTAINER_URL="${BLOB_ENDPOINT%/}/site-media"
echo "Static Website URL: $STATIC_WEB_URL"

echo "=== [3/8] Creating Serverless Azure Cosmos DB (CloverleafDB / SiteMedia partitioned by /siteID) ==="
if ! az cosmosdb show --name "$COSMOS_NAME" --resource-group "$RG_NAME" >/dev/null 2>&1; then
  az cosmosdb create \
    --name "$COSMOS_NAME" \
    --resource-group "$RG_NAME" \
    --locations regionName="$LOCATION" failoverPriority=0 isZoneRedundant=False \
    --capabilities EnableServerless \
    --default-consistency-level Session \
    -o none
fi

az cosmosdb sql database create \
  --account-name "$COSMOS_NAME" \
  --resource-group "$RG_NAME" \
  --name CloverleafDB \
  -o none

az cosmosdb sql container create \
  --account-name "$COSMOS_NAME" \
  --resource-group "$RG_NAME" \
  --database-name CloverleafDB \
  --name SiteMedia \
  --partition-key-path "/siteID" \
  -o none

COSMOS_ENDPOINT="$(az cosmosdb show --name "$COSMOS_NAME" --resource-group "$RG_NAME" --query documentEndpoint -o tsv)"
COSMOS_KEY="$(az cosmosdb keys list --name "$COSMOS_NAME" --resource-group "$RG_NAME" --type keys --query primaryMasterKey -o tsv)"

echo "=== [4/8] Creating Azure AI Translator (Free F0 Tier) ==="
TRANSLATOR_REGION="$LOCATION"
if ! az cognitiveservices account show --name "$TRANSLATOR_NAME" --resource-group "$RG_NAME" >/dev/null 2>&1; then
  if ! az cognitiveservices account create \
    --name "$TRANSLATOR_NAME" \
    --resource-group "$RG_NAME" \
    --kind TextTranslation \
    --sku F0 \
    --location "$LOCATION" \
    --yes \
    -o none 2>/dev/null; then
    echo "Regional Translator creation disallowed or unavailable in $LOCATION; falling back to global location..."
    TRANSLATOR_REGION="global"
    az cognitiveservices account create \
      --name "$TRANSLATOR_NAME" \
      --resource-group "$RG_NAME" \
      --kind TextTranslation \
      --sku F0 \
      --location global \
      --yes \
      -o none
  fi
else
  TRANSLATOR_REGION="$(az cognitiveservices account show --name "$TRANSLATOR_NAME" --resource-group "$RG_NAME" --query location -o tsv | tr '[:upper:]' '[:lower:]' | tr -d ' ')"
fi
TRANSLATOR_KEY="$(az cognitiveservices account keys list --name "$TRANSLATOR_NAME" --resource-group "$RG_NAME" --query key1 -o tsv)"

echo "=== [5/8] Deploying Managed Connections & 6 Consumption Logic Apps via ARM ==="
"$PYTHON_BIN" "$REPO_ROOT/infra/build_arm_template.py"
ARM_OUT="$(az deployment group create \
  --name "cloverleaf-workflows-deploy" \
  --resource-group "$RG_NAME" \
  --template-file "$REPO_ROOT/infra/azuredeploy.json" \
  --parameters \
    location="$LOCATION" \
    storageAccountName="$STORAGE_NAME" \
    storageAccountKey="$STORAGE_KEY" \
    cosmosAccountName="$COSMOS_NAME" \
    cosmosAccountKey="$COSMOS_KEY" \
    translatorKey="$TRANSLATOR_KEY" \
    translatorRegion="$TRANSLATOR_REGION" \
  --query "properties.outputs" \
  -o json)"

echo "=== [6/8] Creating & Publishing Python v2 Azure Function App ==="
if ! az functionapp show --name "$FUNC_NAME" --resource-group "$RG_NAME" >/dev/null 2>&1; then
  echo "Attempting Flex Consumption plan in $LOCATION..."
  if ! az functionapp create \
    --name "$FUNC_NAME" \
    --resource-group "$RG_NAME" \
    --storage-account "$STORAGE_NAME" \
    --flexconsumption-location "$LOCATION" \
    --runtime python \
    --runtime-version 3.11 \
    -o none 2>/dev/null; then
    echo "Flex Consumption unavailable in $LOCATION / subscription; creating Linux Consumption (Y1) Function App..."
    az functionapp create \
      --name "$FUNC_NAME" \
      --resource-group "$RG_NAME" \
      --storage-account "$STORAGE_NAME" \
      --consumption-plan-location "$LOCATION" \
      --os-type Linux \
      --runtime python \
      --runtime-version 3.11 \
      --functions-version 4 \
      -o none
  fi
fi

az functionapp config appsettings set \
  --name "$FUNC_NAME" \
  --resource-group "$RG_NAME" \
  --settings \
    "BLOB_ACCOUNT_NAME=$STORAGE_NAME" \
    "BLOB_ACCOUNT_KEY=$STORAGE_KEY" \
    "BLOB_CONTAINER_NAME=site-media" \
    "COSMOS_ENDPOINT=$COSMOS_ENDPOINT" \
    "COSMOS_KEY=$COSMOS_KEY" \
    "COSMOS_DATABASE=CloverleafDB" \
    "COSMOS_CONTAINER=SiteMedia" \
  -o none

az functionapp cors remove --name "$FUNC_NAME" --resource-group "$RG_NAME" --allowed-origins "*" -o none 2>/dev/null || true
az functionapp cors add --name "$FUNC_NAME" --resource-group "$RG_NAME" --allowed-origins "*" -o none

echo "Publishing Python Function code to $FUNC_NAME..."
(
  cd "$REPO_ROOT/functions"
  func azure functionapp publish "$FUNC_NAME" --python --build remote
)

FUNC_HOST="$(az functionapp show --name "$FUNC_NAME" --resource-group "$RG_NAME" --query "defaultHostName || properties.defaultHostName || hostNames[0]" -o tsv 2>/dev/null || true)"
if [ -z "$FUNC_HOST" ]; then
  FUNC_HOST="${FUNC_NAME}.azurewebsites.net"
fi
FUNC_BASE_URL="https://${FUNC_HOST}"

echo "=== [7/8] Writing Public Endpoint Configuration ==="
"$PYTHON_BIN" - "$ARM_OUT" "$STATIC_WEB_URL" "$FUNC_BASE_URL" "$BLOB_CONTAINER_URL" <<'PY'
import json, pathlib, sys
arm_outputs = json.loads(sys.argv[1])
payload = {
    "staticWebUrl": sys.argv[2],
    "iupsUrl": arm_outputs["iupsUrl"],
    "raiUrl": arm_outputs["raiUrl"],
    "ripsUrl": arm_outputs["ripsUrl"],
    "uipsUrl": arm_outputs["uipsUrl"],
    "dipsUrl": arm_outputs["dipsUrl"],
    "transpUrl": arm_outputs["transpUrl"],
    "functionBaseUrl": sys.argv[3],
    "blobContainerUrl": sys.argv[4],
}
pathlib.Path(".env.endpoints.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PY

"$PYTHON_BIN" "$REPO_ROOT/scripts/update_endpoints.py" --endpoints-json "$REPO_ROOT/.env.endpoints.json"

echo "=== [8/8] Uploading Cloverleaf Static Web Portal to Azure Blob \$web ==="
az storage blob upload-batch \
  --account-name "$STORAGE_NAME" \
  --account-key "$STORAGE_KEY" \
  --destination '$web' \
  --source "$REPO_ROOT/frontend" \
  --overwrite true \
  -o none

echo ""
echo "================================================================="
echo "Cloverleaf CW2 Azure Provisioning Complete!"
echo "  Live Portal (\$web) : $STATIC_WEB_URL"
echo "  Function App       : $FUNC_BASE_URL"
echo "  Resource Group     : $RG_NAME ($LOCATION)"
echo "================================================================="
