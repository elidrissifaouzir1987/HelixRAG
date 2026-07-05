"""Connecteur Google Drive (T028, research R8).

Flux OAuth « installed app » : l'admin fournit client_id/client_secret dans la
config de la source ; le service génère une URL d'autorisation (redirect
`urn:ietf:wg:oauth:2.0:oob`), l'admin colle le code, on échange contre des tokens
chiffrés Fernet stockés dans `sources.credentials`. La synchronisation utilise
`changes.list` (page token persisté comme curseur) ; les Google Docs natifs sont
exportés en .docx.

Aucun secret plateforme embarqué (constitution I). Les tokens décryptés sont
injectés dans `config["_credentials"]` par le service ; le service Drive est
construit via `build_drive_service`, monkeypatché à 100 % dans les tests.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, ClassVar

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError

GDRIVE_SLUG = "gdrive"
OOB_REDIRECT = "urn:ietf:wg:oauth:2.0:oob"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

# Types Google natifs → format d'export.
_GOOGLE_EXPORTS = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".pptx",
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
}


class GDriveConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration Google Drive invalide"


def _require(config: dict[str, Any], key: str) -> str:
    value = config.get(key)
    if not value or not isinstance(value, str):
        raise GDriveConfigError(f"Le champ « {key} » est requis.")
    return value


def build_flow(config: dict[str, Any]) -> Any:
    """Flow OAuth installed-app (monkeypatché en test)."""
    from google_auth_oauthlib.flow import Flow

    client_config = {
        "installed": {
            "client_id": _require(config, "client_id"),
            "client_secret": _require(config, "client_secret"),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [OOB_REDIRECT],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES)
    flow.redirect_uri = OOB_REDIRECT
    return flow


def authorize_url(config: dict[str, Any]) -> str:
    flow = build_flow(config)
    url, _state = flow.authorization_url(prompt="consent", access_type="offline")
    return str(url)


def exchange_code(config: dict[str, Any], code: str) -> dict[str, Any]:
    """Échange le code contre des tokens sérialisables (à chiffrer par le service)."""
    flow = build_flow(config)
    flow.fetch_token(code=code)
    creds = flow.credentials
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes or SCOPES),
    }


def build_drive_service(credentials: dict[str, Any]) -> Any:
    """Construit le service Drive à partir des tokens (monkeypatché en test)."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(  # type: ignore[no-untyped-call]
        token=credentials.get("token"),
        refresh_token=credentials.get("refresh_token"),
        token_uri=credentials.get("token_uri"),
        client_id=credentials.get("client_id"),
        client_secret=credentials.get("client_secret"),
        scopes=credentials.get("scopes", SCOPES),
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _service(config: dict[str, Any]) -> Any:
    credentials = config.get("_credentials")
    if not credentials:
        raise AppError("Source Google Drive non autorisée (aucun token).")
    return build_drive_service(credentials)


def _export_name(name: str, mime_type: str) -> str:
    _, suffix = _GOOGLE_EXPORTS.get(mime_type, ("", ""))
    if suffix and not name.endswith(suffix):
        return name + suffix
    return name


def _download(service: Any, file_id: str, mime_type: str) -> bytes:
    if mime_type in _GOOGLE_EXPORTS:
        export_mime, _ = _GOOGLE_EXPORTS[mime_type]
        return bytes(
            service.files().export(fileId=file_id, mimeType=export_mime).execute()
        )
    return bytes(service.files().get_media(fileId=file_id).execute())


def _list_files(service: Any, config: dict[str, Any]) -> list[dict[str, Any]]:
    query_parts = ["trashed = false", "mimeType != 'application/vnd.google-apps.folder'"]
    folder_id = config.get("folder_id")
    if folder_id:
        query_parts.append(f"'{folder_id}' in parents")
    query = " and ".join(query_parts)
    files: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        resp = (
            service.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, mimeType)",
                pageToken=page_token,
            )
            .execute()
        )
        files.extend(resp.get("files", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return files


class GDriveConnector:
    slug: ClassVar[str] = GDRIVE_SLUG
    title: ClassVar[str] = "Google Drive"
    description: ClassVar[str] = "Synchroniser les documents d'un dossier Google Drive."
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["client_id", "client_secret"],
        "properties": {
            "client_id": {"type": "string", "title": "Client ID OAuth"},
            "client_secret": {
                "type": "string",
                "title": "Client secret OAuth",
                "writeOnly": True,
            },
            "folder_id": {"type": "string", "title": "ID du dossier (optionnel)"},
        },
    }

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        service = _service(config)
        for f in _list_files(service, config):
            data = _download(service, f["id"], f["mimeType"])
            yield DiscoveredItem(
                path=_export_name(f["name"], f["mimeType"]),
                data=data,
                meta={"file_id": f["id"]},
            )

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        # Le sync télécharge directement via discover/changes ; fetch relit par nom.
        service = _service(config)
        for f in _list_files(service, config):
            if _export_name(f["name"], f["mimeType"]) == path:
                return _download(service, f["id"], f["mimeType"])
        raise AppError(f"Fichier Drive introuvable : {path}")

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        service = _service(config)
        page_token = (cursor or {}).get("page_token")
        items: list[DiscoveredItem] = []
        if not page_token:
            # Amorçage : découverte complète + start page token pour la suite.
            async for item in self.discover(config):
                items.append(item)
            start = service.changes().getStartPageToken().execute()
            return items, {"page_token": start.get("startPageToken")}

        token: str | None = page_token
        new_start: str | None = None
        while token:
            resp = (
                service.changes()
                .list(pageToken=token, fields=(
                    "nextPageToken, newStartPageToken, "
                    "changes(fileId, removed, file(id, name, mimeType, trashed))"
                ))
                .execute()
            )
            for change in resp.get("changes", []):
                file = change.get("file") or {}
                path = _export_name(file.get("name", change["fileId"]), file.get("mimeType", ""))
                if change.get("removed") or file.get("trashed"):
                    items.append(DiscoveredItem(path=path, data=b"", meta={"deleted": True}))
                    continue
                file_id = change["fileId"]
                data = _download(service, file_id, file.get("mimeType", ""))
                items.append(DiscoveredItem(path=path, data=data, meta={"file_id": file_id}))
            new_start = resp.get("newStartPageToken") or new_start
            token = resp.get("nextPageToken")
        return items, {"page_token": new_start or page_token}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        token = (cursor or {}).get("page_token")
        return "synchronisé" if token else None
