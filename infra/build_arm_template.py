from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Content-Type": "application/json",
}

COSMOS_DB_NAME = "CloverleafDB"
COSMOS_CONTAINER_NAME = "SiteMedia"
BLOB_CONTAINER_PATH = "/site-media"


def _response_action(
    status_code: int,
    body: Any,
    run_after: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    return {
        "type": "Response",
        "kind": "Http",
        "runAfter": run_after or {},
        "inputs": {
            "statusCode": status_code,
            "headers": dict(CORS_HEADERS),
            "body": body,
        },
    }


def _wrap_with_options_preflight(main_actions: dict[str, Any]) -> dict[str, Any]:
    return {
        "Handle_OPTIONS_Preflight": {
            "type": "If",
            "runAfter": {},
            "expression": {
                "or": [
                    {
                        "equals": [
                            "@toUpper(coalesce(triggerOutputs()['headers']?['x-ms-client-request-method'], ''))",
                            "OPTIONS",
                        ]
                    },
                    {
                        "equals": [
                            "@toUpper(coalesce(triggerOutputs()?['method'], ''))",
                            "OPTIONS",
                        ]
                    },
                ]
            },
            "actions": {
                "Response_Preflight": _response_action(200, {"ok": True})
            },
            "else": {
                "actions": main_actions,
            },
        }
    }


def _connections_param(use_blob: bool, use_cosmos: bool) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    def_param = {"$connections": {"defaultValue": {}, "type": "Object"}}
    val: dict[str, Any] = {}
    depends: list[str] = []
    if use_blob:
        val["azureblob"] = {
            "connectionId": "[resourceId('Microsoft.Web/connections', 'cloverleaf-azureblob')]",
            "connectionName": "cloverleaf-azureblob",
            "id": "[subscriptionResourceId('Microsoft.Web/locations/managedApis', parameters('location'), 'azureblob')]",
        }
        depends.append("[resourceId('Microsoft.Web/connections', 'cloverleaf-azureblob')]")
    if use_cosmos:
        val["documentdb"] = {
            "connectionId": "[resourceId('Microsoft.Web/connections', 'cloverleaf-documentdb')]",
            "connectionName": "cloverleaf-documentdb",
            "id": "[subscriptionResourceId('Microsoft.Web/locations/managedApis', parameters('location'), 'documentdb')]",
        }
        depends.append("[resourceId('Microsoft.Web/connections', 'cloverleaf-documentdb')]")
    res_param = {"$connections": {"value": val}}
    return def_param, res_param, depends


def _workflow_resource(
    name: str,
    method: str,
    relative_path: str,
    main_actions: dict[str, Any],
    use_blob: bool = False,
    use_cosmos: bool = False,
    extra_def_params: dict[str, Any] | None = None,
    extra_res_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    def_params, res_params, depends = _connections_param(use_blob, use_cosmos)
    if not use_blob and not use_cosmos:
        def_params = {}
        res_params = {}
    if extra_def_params:
        def_params.update(extra_def_params)
    if extra_res_params:
        res_params.update(extra_res_params)

    return {
        "type": "Microsoft.Logic/workflows",
        "apiVersion": "2019-05-01",
        "name": name,
        "location": "[parameters('location')]",
        "dependsOn": depends,
        "properties": {
            "state": "Enabled",
            "definition": {
                "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
                "contentVersion": "1.0.0.0",
                "parameters": def_params,
                "triggers": {
                    "When_an_HTTP_request_is_received": {
                        "type": "Request",
                        "kind": "Http",
                        "inputs": {
                            "method": method,
                            "relativePath": relative_path,
                        },
                    }
                },
                "actions": _wrap_with_options_preflight(main_actions),
                "outputs": {},
            },
            "parameters": res_params,
        },
    }


def _cosmos_docs_path() -> str:
    return (
        "/v2/cosmosdb/@{encodeURIComponent('AccountNameFromSettings')}"
        f"/dbs/@{{encodeURIComponent('{COSMOS_DB_NAME}')}}"
        f"/colls/@{{encodeURIComponent('{COSMOS_CONTAINER_NAME}')}}/docs"
    )


def _get_all_cosmos_action(run_after: dict[str, list[str]] | None = None) -> dict[str, Any]:
    return {
        "type": "ApiConnection",
        "runAfter": run_after or {},
        "inputs": {
            "host": {
                "connection": {
                    "name": "@parameters('$connections')['documentdb']['connectionId']"
                }
            },
            "method": "get",
            "path": _cosmos_docs_path(),
        },
    }


def _form_str_expr(field_name: str) -> str:
    raw = f"string(coalesce(triggerFormDataValue('{field_name}'), ''))"
    is_cd = (
        f"and(startsWith({raw}, '{{'), endsWith({raw}, '}}'), "
        f"contains({raw}, '\"$content\"'), contains({raw}, '\"$content-type\"'))"
    )
    safe_b64 = f"coalesce(json(if({is_cd}, {raw}, '{{}}'))?['$content'], '')"
    return f"@{{if({is_cd}, base64ToString({safe_b64}), {raw})}}"


def _build_iups_workflow() -> dict[str, Any]:
    # First normalize multipart form fields into guaranteed UTF-8 strings via Compose,
    # then sanitize spaces, '#', '(', ')' and '?' from blob storage filename while keeping raw fileName in Cosmos DB
    sanitized_name_expr = (
        "@{concat(string(ticks(utcNow())), '_', "
        "replace(replace(replace(replace(replace("
        "outputs('Parse_Form_Fields')['fileName'], ' ', '_'), '#', ''), '(', ''), ')', ''), '?', ''))}"
    )
    main_actions = {
        "Parse_Form_Fields": {
            "type": "Compose",
            "runAfter": {},
            "inputs": {
                "fileName": _form_str_expr("fileName"),
                "siteID": _form_str_expr("siteID"),
                "userID": _form_str_expr("userID"),
                "userName": _form_str_expr("userName"),
                "mediaType": _form_str_expr("mediaType"),
                "notes": _form_str_expr("notes"),
                "status": _form_str_expr("status"),
            },
        },
        "Create_blob_(V2)": {
            "type": "ApiConnection",
            "runAfter": {
                "Parse_Form_Fields": ["Succeeded"],
            },
            "inputs": {
                "host": {
                    "connection": {
                        "name": "@parameters('$connections')['azureblob']['connectionId']"
                    }
                },
                "method": "post",
                "body": "@triggerFormDataValue('File')",
                "headers": {
                    "ReadFileMetadataFromServer": True,
                },
                "path": "/v2/datasets/@{encodeURIComponent(encodeURIComponent('AccountNameFromSettings'))}/files",
                "queries": {
                    "folderPath": BLOB_CONTAINER_PATH,
                    "name": sanitized_name_expr,
                    "queryParametersSingleEncoded": True,
                },
            },
        },
        "Create_or_update_document_(V3)": {
            "type": "ApiConnection",
            "runAfter": {
                "Create_blob_(V2)": ["Succeeded"],
            },
            "inputs": {
                "host": {
                    "connection": {
                        "name": "@parameters('$connections')['documentdb']['connectionId']"
                    }
                },
                "method": "post",
                "path": _cosmos_docs_path(),
                "headers": {
                    "x-ms-documentdb-raw-partitionkey": "@{concat('\"', outputs('Parse_Form_Fields')['siteID'], '\"')}",
                },
                "body": {
                    "id": "rec_@{ticks(utcNow())}",
                    "siteID": "@{outputs('Parse_Form_Fields')['siteID']}",
                    "userID": "@{outputs('Parse_Form_Fields')['userID']}",
                    "userName": "@{outputs('Parse_Form_Fields')['userName']}",
                    "fileName": "@{outputs('Parse_Form_Fields')['fileName']}",
                    "mediaType": "@{outputs('Parse_Form_Fields')['mediaType']}",
                    "notes": "@{outputs('Parse_Form_Fields')['notes']}",
                    "status": "@{outputs('Parse_Form_Fields')['status']}",
                    "uploadedAt": "@{utcNow()}",
                    "filePath": "@{body('Create_blob_(V2)')?['Path']}",
                    "blobName": "@{body('Create_blob_(V2)')?['Name']}",
                    "fileLocator": "@{body('Create_blob_(V2)')?['Id']}",
                },
            },
        },
        "Response_Created": _response_action(
            status_code=201,
            body="@body('Create_or_update_document_(V3)')",
            run_after={"Create_or_update_document_(V3)": ["Succeeded"]},
        ),
    }
    return _workflow_resource(
        name="la-cloverleaf-iups",
        method="POST",
        relative_path="/api/media",
        main_actions=main_actions,
        use_blob=True,
        use_cosmos=True,
    )


def _build_rai_workflow() -> dict[str, Any]:
    main_actions = {
        "Get_all_documents_(V3)": _get_all_cosmos_action(),
        "Response_List": _response_action(
            status_code=200,
            body="@coalesce(body('Get_all_documents_(V3)')?['Documents'], createArray())",
            run_after={"Get_all_documents_(V3)": ["Succeeded"]},
        ),
    }
    return _workflow_resource(
        name="la-cloverleaf-rai",
        method="GET",
        relative_path="/api/media",
        main_actions=main_actions,
        use_cosmos=True,
    )


def _filter_by_id_action(run_after_action: str = "Get_all_documents_(V3)") -> dict[str, Any]:
    return {
        "type": "Query",
        "runAfter": {run_after_action: ["Succeeded"]},
        "inputs": {
            "from": "@coalesce(body('Get_all_documents_(V3)')?['Documents'], createArray())",
            "where": "@equals(item()?['id'], triggerOutputs()?['relativePathParameters']?['id'])",
        },
    }


def _build_rips_workflow() -> dict[str, Any]:
    main_actions = {
        "Get_all_documents_(V3)": _get_all_cosmos_action(),
        "Filter_by_id": _filter_by_id_action(),
        "Check_Found": {
            "type": "If",
            "runAfter": {"Filter_by_id": ["Succeeded"]},
            "expression": {
                "equals": ["@length(body('Filter_by_id'))", 0]
            },
            "actions": {
                "Response_Not_Found": _response_action(
                    404,
                    {"error": "Media record not found", "id": "@{triggerOutputs()?['relativePathParameters']?['id']}"},
                )
            },
            "else": {
                "actions": {
                    "Response_Item": _response_action(200, "@first(body('Filter_by_id'))")
                }
            },
        },
    }
    return _workflow_resource(
        name="la-cloverleaf-rips",
        method="GET",
        relative_path="/api/media/{id}",
        main_actions=main_actions,
        use_cosmos=True,
    )


def _build_uips_workflow() -> dict[str, Any]:
    new_site_expr = "@coalesce(triggerBody()?['siteID'], first(body('Filter_by_id'))?['siteID'])"
    old_site_expr = "@first(body('Filter_by_id'))?['siteID']"
    main_actions = {
        "Get_all_documents_(V3)": _get_all_cosmos_action(),
        "Filter_by_id": _filter_by_id_action(),
        "Check_Found": {
            "type": "If",
            "runAfter": {"Filter_by_id": ["Succeeded"]},
            "expression": {
                "equals": ["@length(body('Filter_by_id'))", 0]
            },
            "actions": {
                "Response_Not_Found": _response_action(
                    404,
                    {"error": "Media record not found", "id": "@{triggerOutputs()?['relativePathParameters']?['id']}"},
                )
            },
            "else": {
                "actions": {
                    "Upsert_updated_document": {
                        "type": "ApiConnection",
                        "runAfter": {},
                        "inputs": {
                            "host": {
                                "connection": {
                                    "name": "@parameters('$connections')['documentdb']['connectionId']"
                                }
                            },
                            "method": "post",
                            "path": _cosmos_docs_path(),
                            "headers": {
                                "x-ms-documentdb-is-upsert": "true",
                                "x-ms-documentdb-raw-partitionkey": "@{concat('\"', coalesce(triggerBody()?['siteID'], first(body('Filter_by_id'))?['siteID']), '\"')}",
                            },
                            "body": {
                                "id": "@{first(body('Filter_by_id'))?['id']}",
                                "siteID": "@{coalesce(triggerBody()?['siteID'], first(body('Filter_by_id'))?['siteID'])}",
                                "userID": "@{coalesce(triggerBody()?['userID'], first(body('Filter_by_id'))?['userID'])}",
                                "userName": "@{coalesce(triggerBody()?['userName'], first(body('Filter_by_id'))?['userName'])}",
                                "fileName": "@{coalesce(triggerBody()?['fileName'], first(body('Filter_by_id'))?['fileName'])}",
                                "mediaType": "@{coalesce(triggerBody()?['mediaType'], first(body('Filter_by_id'))?['mediaType'])}",
                                "notes": "@{coalesce(triggerBody()?['notes'], first(body('Filter_by_id'))?['notes'])}",
                                "status": "@{coalesce(triggerBody()?['status'], first(body('Filter_by_id'))?['status'], 'Pending Review')}",
                                "uploadedAt": "@{first(body('Filter_by_id'))?['uploadedAt']}",
                                "filePath": "@{first(body('Filter_by_id'))?['filePath']}",
                                "blobName": "@{first(body('Filter_by_id'))?['blobName']}",
                                "fileLocator": "@{first(body('Filter_by_id'))?['fileLocator']}",
                            },
                        },
                    },
                    "If_Partition_Changed": {
                        "type": "If",
                        "runAfter": {"Upsert_updated_document": ["Succeeded"]},
                        "expression": {
                            "not": {
                                "equals": [new_site_expr, old_site_expr]
                            }
                        },
                        "actions": {
                            "Delete_old_partition_document": {
                                "type": "ApiConnection",
                                "runAfter": {},
                                "inputs": {
                                    "host": {
                                        "connection": {
                                            "name": "@parameters('$connections')['documentdb']['connectionId']"
                                        }
                                    },
                                    "method": "delete",
                                    "path": f"{_cosmos_docs_path()}/@{{encodeURIComponent(first(body('Filter_by_id'))?['id'])}}",
                                    "headers": {
                                        "x-ms-documentdb-raw-partitionkey": "@{concat('\"', first(body('Filter_by_id'))?['siteID'], '\"')}",
                                    },
                                },
                            }
                        },
                        "else": {"actions": {}},
                    },
                    "Response_Updated": _response_action(
                        status_code=200,
                        body="@body('Upsert_updated_document')",
                        run_after={"If_Partition_Changed": ["Succeeded"]},
                    ),
                }
            },
        },
    }
    return _workflow_resource(
        name="la-cloverleaf-uips",
        method="PUT",
        relative_path="/api/media/{id}",
        main_actions=main_actions,
        use_cosmos=True,
    )


def _build_dips_workflow() -> dict[str, Any]:
    main_actions = {
        "Get_all_documents_(V3)": _get_all_cosmos_action(),
        "Filter_by_id": _filter_by_id_action(),
        "Check_Found": {
            "type": "If",
            "runAfter": {"Filter_by_id": ["Succeeded"]},
            "expression": {
                "equals": ["@length(body('Filter_by_id'))", 0]
            },
            "actions": {
                "Response_Not_Found": _response_action(
                    404,
                    {"error": "Media record not found", "id": "@{triggerOutputs()?['relativePathParameters']?['id']}"},
                )
            },
            "else": {
                "actions": {
                    "Delete_blob_(V2)": {
                        "type": "ApiConnection",
                        "runAfter": {},
                        "inputs": {
                            "host": {
                                "connection": {
                                    "name": "@parameters('$connections')['azureblob']['connectionId']"
                                }
                            },
                            "method": "delete",
                            "path": (
                                "/v2/datasets/@{encodeURIComponent(encodeURIComponent('AccountNameFromSettings'))}"
                                "/files/@{encodeURIComponent(encodeURIComponent(coalesce("
                                "first(body('Filter_by_id'))?['fileLocator'], "
                                "first(body('Filter_by_id'))?['filePath'])))}"
                            ),
                        },
                    },
                    "Check_Blob_Delete_Status": {
                        "type": "If",
                        "runAfter": {"Delete_blob_(V2)": ["Succeeded", "Failed"]},
                        "expression": {
                            "or": [
                                {"equals": ["@outputs('Delete_blob_(V2)')?['statusCode']", 200]},
                                {"equals": ["@outputs('Delete_blob_(V2)')?['statusCode']", 202]},
                                {"equals": ["@outputs('Delete_blob_(V2)')?['statusCode']", 204]},
                                {"equals": ["@outputs('Delete_blob_(V2)')?['statusCode']", 404]},
                            ]
                        },
                        "actions": {
                            "Delete_cosmos_document": {
                                "type": "ApiConnection",
                                "runAfter": {},
                                "inputs": {
                                    "host": {
                                        "connection": {
                                            "name": "@parameters('$connections')['documentdb']['connectionId']"
                                        }
                                    },
                                    "method": "delete",
                                    "path": f"{_cosmos_docs_path()}/@{{encodeURIComponent(first(body('Filter_by_id'))?['id'])}}",
                                    "headers": {
                                        "x-ms-documentdb-raw-partitionkey": "@{concat('\"', first(body('Filter_by_id'))?['siteID'], '\"')}",
                                    },
                                },
                            },
                            "Response_Deleted": _response_action(
                                status_code=200,
                                body={
                                    "deleted": True,
                                    "id": "@{first(body('Filter_by_id'))?['id']}",
                                    "siteID": "@{first(body('Filter_by_id'))?['siteID']}",
                                },
                                run_after={"Delete_cosmos_document": ["Succeeded"]},
                            ),
                        },
                        "else": {
                            "actions": {
                                "Response_Blob_Delete_Failed": _response_action(
                                    status_code=502,
                                    body={
                                        "error": "Failed to delete blob from /site-media",
                                        "blobStatus": "@{outputs('Delete_blob_(V2)')?['statusCode']}",
                                    },
                                )
                            }
                        },
                    },
                }
            },
        },
    }
    return _workflow_resource(
        name="la-cloverleaf-dips",
        method="DELETE",
        relative_path="/api/media/{id}",
        main_actions=main_actions,
        use_blob=True,
        use_cosmos=True,
    )


def _build_transp_workflow() -> dict[str, Any]:
    main_actions = {
        "Call_Translator_endpoint": {
            "type": "Http",
            "runAfter": {},
            "runtimeConfiguration": {
                "secureData": {
                    "properties": ["inputs"]
                }
            },
            "inputs": {
                "method": "POST",
                "uri": "https://api.cognitive.microsofttranslator.com/translate",
                "queries": {
                    "api-version": "3.0",
                    "to": "@{coalesce(triggerBody()?['to'], 'pl')}",
                },
                "headers": {
                    "Content-Type": "application/json",
                    "Ocp-Apim-Subscription-Key": "@parameters('translatorKey')",
                    "Ocp-Apim-Subscription-Region": "@parameters('translatorRegion')",
                },
                "body": [
                    {
                        "text": "@{coalesce(triggerBody()?['text'], '')}",
                    }
                ],
            },
        },
        "Response_Translated": _response_action(
            status_code=200,
            body="@body('Call_Translator_endpoint')",
            run_after={"Call_Translator_endpoint": ["Succeeded"]},
        ),
    }
    return _workflow_resource(
        name="la-cloverleaf-transp",
        method="POST",
        relative_path="/api/translate",
        main_actions=main_actions,
        extra_def_params={
            "translatorKey": {"type": "SecureString"},
            "translatorRegion": {"type": "String"},
        },
        extra_res_params={
            "translatorKey": {"value": "[parameters('translatorKey')]"},
            "translatorRegion": {"value": "[parameters('translatorRegion')]"},
        },
    )


def build_arm_template() -> dict[str, Any]:
    blob_connection = {
        "type": "Microsoft.Web/connections",
        "apiVersion": "2016-06-01",
        "name": "cloverleaf-azureblob",
        "location": "[parameters('location')]",
        "properties": {
            "displayName": "Cloverleaf Blob Storage Connection",
            "api": {
                "id": "[subscriptionResourceId('Microsoft.Web/locations/managedApis', parameters('location'), 'azureblob')]"
            },
            "parameterValues": {
                "accountName": "[parameters('storageAccountName')]",
                "accessKey": "[parameters('storageAccountKey')]",
            },
        },
    }
    cosmos_connection = {
        "type": "Microsoft.Web/connections",
        "apiVersion": "2016-06-01",
        "name": "cloverleaf-documentdb",
        "location": "[parameters('location')]",
        "properties": {
            "displayName": "Cloverleaf Cosmos DB Connection",
            "api": {
                "id": "[subscriptionResourceId('Microsoft.Web/locations/managedApis', parameters('location'), 'documentdb')]"
            },
            "parameterValues": {
                "databaseAccount": "[parameters('cosmosAccountName')]",
                "accessKey": "[parameters('cosmosAccountKey')]",
            },
        },
    }

    workflows = [
        _build_iups_workflow(),
        _build_rai_workflow(),
        _build_rips_workflow(),
        _build_uips_workflow(),
        _build_dips_workflow(),
        _build_transp_workflow(),
    ]

    output_map = {
        "iupsUrl": "la-cloverleaf-iups",
        "raiUrl": "la-cloverleaf-rai",
        "ripsUrl": "la-cloverleaf-rips",
        "uipsUrl": "la-cloverleaf-uips",
        "dipsUrl": "la-cloverleaf-dips",
        "transpUrl": "la-cloverleaf-transp",
    }
    outputs = {
        out_name: {
            "type": "object",
            "value": f"[listCallbackUrl(resourceId('Microsoft.Logic/workflows/triggers', '{wf_name}', 'When_an_HTTP_request_is_received'), '2019-05-01')]",
        }
        for out_name, wf_name in output_map.items()
    }

    return {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {
            "location": {"type": "string"},
            "storageAccountName": {"type": "string"},
            "storageAccountKey": {"type": "securestring"},
            "cosmosAccountName": {"type": "string"},
            "cosmosAccountKey": {"type": "securestring"},
            "translatorKey": {"type": "securestring"},
            "translatorRegion": {"type": "string"},
        },
        "resources": [blob_connection, cosmos_connection, *workflows],
        "outputs": outputs,
    }


def main() -> None:
    out_path = Path(__file__).resolve().parent / "azuredeploy.json"
    template = build_arm_template()
    out_path.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
