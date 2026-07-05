"""Connecteur SharePoint (005, R4, US3).

Bibliothèques de documents via Microsoft Graph en *client credentials* (msal
``ConfidentialClientApplication``, scope ``.default``). L'admin enregistre une
application (tenant_id, client_id) et fournit le ``client_secret`` via le champ
credentials chiffré des sources (Fernet) ; il n'est jamais relu ni logué.

``discover`` liste les fichiers du drive (extensions supportées seulement),
``changes`` utilise le *delta link* Graph persisté dans le curseur, ``fetch``
télécharge le contenu. Les fichiers binaires passent par le pipeline normal (mêmes
familles de formats que l'upload).

Les erreurs 401/403 donnent un message actionnable SANS exposer le secret. Le
client Graph est construit via ``build_graph_client``, monkeypatché à 100 % dans
les tests (aucun réseau).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, ClassVar

import httpx

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError
from helixrag_core.ingestion.extractors.base import is_supported

SHAREPOINT_SLUG = "sharepoint"

_GRAPH_ROOT = "https://graph.microsoft.com/v1.0"
_GRAPH_SCOPE = ["https://graph.microsoft.com/.default"]
_AUTHORITY = "https://login.microsoftonline.com/{tenant_id}"


class SharePointConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration SharePoint invalide"


class SharePointAuthError(AppError):
    code = "source_auth_failed"
    status = 502
    default_message = "Authentification SharePoint refusée"


def _require(config: dict[str, Any], key: str) -> str:
    value = config.get(key)
    if not value or not isinstance(value, str):
        raise SharePointConfigError(f"Le champ « {key} » est requis.")
    return value


def _client_secret(config: dict[str, Any]) -> str:
    creds = config.get("_credentials") or {}
    secret = creds.get("client_secret") if isinstance(creds, dict) else None
    if not secret:
        raise SharePointConfigError(
            "Secret client SharePoint manquant (à saisir dans le formulaire)."
        )
    return str(secret)


# ── Authentification (msal client credentials) ───────────────────────────────


def acquire_token(config: dict[str, Any]) -> str:
    """Jeton d'accès Graph via client credentials (monkeypatché en test)."""
    import msal

    app = msal.ConfidentialClientApplication(
        client_id=_require(config, "client_id"),
        authority=_AUTHORITY.format(tenant_id=_require(config, "tenant_id")),
        client_credential=_client_secret(config),
    )
    result = app.acquire_token_for_client(scopes=_GRAPH_SCOPE)
    if not isinstance(result, dict) or "access_token" not in result:
        # NE JAMAIS inclure le secret : seuls les champs d'erreur non sensibles.
        err = result.get("error") if isinstance(result, dict) else "inconnue"
        desc = result.get("error_description", "") if isinstance(result, dict) else ""
        raise SharePointAuthError(
            f"Impossible d'obtenir un jeton SharePoint ({err}). "
            "Vérifiez tenant_id, client_id et le secret client (permissions "
            "Sites.Read.All accordées et consenties)."
            + (f" Détail : {desc[:200]}" if desc else "")
        )
    return str(result["access_token"])


def build_graph_client(token: str) -> httpx.Client:
    """Client HTTP authentifié pour Graph (monkeypatché en test)."""
    return httpx.Client(
        base_url=_GRAPH_ROOT,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
        follow_redirects=True,
    )


def _client(config: dict[str, Any]) -> httpx.Client:
    return build_graph_client(acquire_token(config))


def _raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code in (401, 403):
        raise SharePointAuthError(
            "Accès SharePoint refusé (jeton invalide/expiré ou permissions "
            "insuffisantes). Vérifiez les permissions d'application accordées."
        )
    if resp.status_code >= 400:
        raise AppError(
            f"Erreur Graph SharePoint {resp.status_code} sur {resp.request.url.path}."
        )


# ── Résolution site + drive ───────────────────────────────────────────────────


def _site_id(client: httpx.Client, config: dict[str, Any]) -> str:
    """Résout l'ID du site à partir de son URL (hostname + chemin serveur)."""
    site_url = _require(config, "site_url")
    parsed = httpx.URL(site_url)
    host = parsed.host
    path = parsed.path.rstrip("/")
    lookup = f"/sites/{host}:{path}" if path else f"/sites/{host}"
    resp = client.get(lookup)
    _raise_for_status(resp)
    site_id = resp.json().get("id")
    if not site_id:
        raise AppError(f"Site SharePoint introuvable : {site_url}")
    return str(site_id)


def _drive_id(client: httpx.Client, config: dict[str, Any], site_id: str) -> str:
    resp = client.get(f"/sites/{site_id}/drives")
    _raise_for_status(resp)
    drives = resp.json().get("value", [])
    wanted = config.get("drive_name")
    if wanted:
        for drive in drives:
            if drive.get("name") == wanted:
                return str(drive["id"])
        raise AppError(f"Bibliothèque SharePoint introuvable : {wanted}")
    if not drives:
        raise AppError("Aucune bibliothèque de documents sur ce site SharePoint.")
    return str(drives[0]["id"])


# ── Parcours des fichiers ─────────────────────────────────────────────────────


def _drive_path(item: dict[str, Any]) -> str:
    """Chemin lisible d'un fichier dans le drive (parentReference.path + nom)."""
    name = item.get("name", "")
    parent = (item.get("parentReference") or {}).get("path", "")
    if parent and ":" in parent:
        parent = parent.split(":", 1)[1]
    parent = parent.strip("/")
    return f"{parent}/{name}" if parent else name


def _iter_delta(
    client: httpx.Client, drive_id: str, delta_link: str | None
) -> tuple[list[dict[str, Any]], str | None]:
    """Parcourt le flux delta du drive. Retourne (items, nouveau_delta_link)."""
    url: str | None = delta_link or f"/drives/{drive_id}/root/delta"
    items: list[dict[str, Any]] = []
    next_delta: str | None = None
    while url:
        resp = client.get(url)
        _raise_for_status(resp)
        payload = resp.json()
        items.extend(payload.get("value", []))
        next_link = payload.get("@odata.nextLink")
        next_delta = payload.get("@odata.deltaLink") or next_delta
        url = next_link
    return items, next_delta


def _download(client: httpx.Client, drive_id: str, item_id: str) -> bytes:
    resp = client.get(f"/drives/{drive_id}/items/{item_id}/content")
    _raise_for_status(resp)
    return resp.content


class SharePointConnector:
    slug: ClassVar[str] = SHAREPOINT_SLUG
    title: ClassVar[str] = "SharePoint"
    description: ClassVar[str] = (
        "Synchroniser une bibliothèque de documents SharePoint (Microsoft Graph)."
    )
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["tenant_id", "client_id", "site_url", "client_secret"],
        "properties": {
            "tenant_id": {"type": "string", "title": "Tenant ID"},
            "client_id": {"type": "string", "title": "Client ID (application)"},
            "site_url": {"type": "string", "title": "URL du site SharePoint"},
            "drive_name": {
                "type": "string",
                "title": "Bibliothèque (optionnel, défaut : la première)",
            },
            "client_secret": {
                "type": "string",
                "title": "Secret client",
                "writeOnly": True,
            },
        },
    }

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        client = _client(config)
        try:
            site_id = _site_id(client, config)
            drive_id = _drive_id(client, config, site_id)
            items, _delta = _iter_delta(client, drive_id, None)
            for item in items:
                if "file" not in item or item.get("deleted"):
                    continue
                name = item.get("name", "")
                if not is_supported(name):
                    continue
                data = _download(client, drive_id, item["id"])
                yield DiscoveredItem(
                    path=_drive_path(item),
                    data=data,
                    meta={"location": item.get("webUrl", ""), "item_id": item["id"]},
                )
        finally:
            client.close()

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        client = _client(config)
        try:
            site_id = _site_id(client, config)
            drive_id = _drive_id(client, config, site_id)
            items, _delta = _iter_delta(client, drive_id, None)
            for item in items:
                if "file" in item and _drive_path(item) == path:
                    return _download(client, drive_id, item["id"])
            raise AppError(f"Fichier SharePoint introuvable : {path}")
        finally:
            client.close()

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Delta Graph : le curseur porte ``{delta_link}``. Sans curseur, découverte
        complète (le premier delta renvoie tout l'existant + son delta link).
        """
        client = _client(config)
        try:
            site_id = _site_id(client, config)
            drive_id = _drive_id(client, config, site_id)
            delta_link = (cursor or {}).get("delta_link")
            raw_items, next_delta = _iter_delta(client, drive_id, delta_link)
            items: list[DiscoveredItem] = []
            for item in raw_items:
                if "folder" in item and "file" not in item:
                    continue
                name = item.get("name", "")
                path = _drive_path(item)
                if item.get("deleted"):
                    items.append(
                        DiscoveredItem(path=path, data=b"", meta={"deleted": True})
                    )
                    continue
                if "file" not in item or not is_supported(name):
                    continue
                data = _download(client, drive_id, item["id"])
                items.append(
                    DiscoveredItem(
                        path=path,
                        data=data,
                        meta={"location": item.get("webUrl", ""), "item_id": item["id"]},
                    )
                )
            new_cursor = {"delta_link": next_delta} if next_delta else (cursor or {})
            return items, new_cursor
        finally:
            client.close()

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        return "synchronisé" if (cursor or {}).get("delta_link") else None
