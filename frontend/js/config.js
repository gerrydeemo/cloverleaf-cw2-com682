// Cloverleaf Industries — Public Runtime Endpoint Configuration
// Populated automatically by scripts/update_endpoints.py after Azure deployment.
// Security note: Zero storage master keys, Cosmos DB keys, or Cognitive Services keys
// are ever stored here. Private Blob Read SAS tokens are issued dynamically by the
// Python Azure Function, and Azure AI Translator credentials remain server-side in
// the la-cloverleaf-transp proxy Consumption Logic App.
window.CLOVERLEAF_CONFIG = {
  iupsUrl: "",
  raiUrl: "",
  ripsUrl: "",
  uipsUrl: "",
  dipsUrl: "",
  transpUrl: "",
  functionBaseUrl: "",
  blobContainerUrl: "",
};
