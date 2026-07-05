# Écrire un connecteur — Omniscia (HelixRAG)

Un **connecteur** relie une source externe (dossier, dépôt Git, Drive, SharePoint,
flux RSS…) au pipeline d'ingestion d'Omniscia. Écrire un connecteur = implémenter un
petit protocole ; tout l'aval (extraction, chunking, enrichissement, indexation,
citations) est fourni. Un connecteur tiers est un simple package pip, découvert sans
toucher au cœur.

Référence de code : `packages/core/src/helixrag_core/connectors/base.py` et les
connecteurs livrés (`rss.py` est le plus simple à lire).

---

## Le protocole `Connector`

```python
from collections.abc import AsyncIterator
from typing import Any, ClassVar, Protocol, runtime_checkable

@runtime_checkable
class Connector(Protocol):
    slug: ClassVar[str]                 # identifiant unique, ex. "static-pages"
    title: ClassVar[str]                # nom affiché
    description: ClassVar[str]          # une phrase
    config_schema: ClassVar[dict[str, Any]]   # JSON Schema → formulaire admin auto

    def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]: ...
    async def fetch(self, config: dict[str, Any], path: str) -> bytes: ...
    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]: ...
    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]: ...
```

Un `DiscoveredItem` (dataclass figée) est l'unité produite :

```python
@dataclass(frozen=True)
class DiscoveredItem:
    path: str                                   # identité STABLE de l'élément
    data: bytes                                 # contenu brut (deviendra un document)
    meta: dict[str, Any] = field(default_factory=dict)   # ex. {"location": url}
```

### Rôle de chaque membre

| Membre | Rôle |
|---|---|
| `slug` / `title` / `description` | identité et présentation dans l'UI |
| `config_schema` | JSON Schema : Omniscia en **rend le formulaire admin** automatiquement. Un champ sensible porte `"writeOnly": True` |
| `discover(config)` | **listing complet** : itère (async) tous les éléments. Utilisé au premier import et pour le rechargement complet |
| `fetch(config, path)` | renvoie les **octets** d'un élément par son `path` (contenu à jour) |
| `changes(config, cursor)` | **delta incrémental** : renvoie `(items_modifiés, nouveau_cursor)` à partir d'un curseur opaque. C'est ce qu'appelle une synchro |
| `map_permissions(config)` | indice de permission par élément. **v1 : renvoyer `{}`** (visibilité portée par la collection) |

> `path` est l'**identité** d'un élément entre deux synchros : il doit être
> **déterministe et stable**. Deux runs qui décrivent le même élément distant
> doivent produire le **même** `path` (sinon : doublons, ou fausses suppressions).

---

## Cycle de synchro

À chaque run d'une source, le cœur (`source_service.run_sync`) :

1. lit le **curseur** persisté de la source ;
2. appelle `changes(config, cursor)` → `(items, new_cursor)` ;
3. pour chaque `item`, crée un job d'ingestion (ou marque `unchanged`) ; un `item`
   au `data` vide/marqueur de suppression déclenche une **suppression** ;
4. tout `path` connu **absent** du run → document orphelin passé à **`removed`**
   (suppression logique, versions et historique préservés) ;
5. persiste `new_cursor` sur la source et enregistre un **`SourceRun`** avec les
   stats `{discovered, ingested, unchanged, removed, failed}` (consommées par la
   console admin) ;
6. toute erreur → `SourceRun` `error` + source `error`, avec message lisible.

Le **curseur** est un `dict` **opaque** que vous contrôlez entièrement : un SHA Git,
un page-token Drive, une liste d'`id` déjà vus (RSS), etc. Il doit être sérialisable
JSON et rester borné (RSS garde les 500 derniers `id`).

---

## Secrets write-only chiffrés

Un connecteur authentifié déclare son champ sensible dans `config_schema` avec
`"writeOnly": True` :

```python
config_schema: ClassVar[dict[str, Any]] = {
    "type": "object",
    "required": ["base_url", "email", "api_token"],
    "properties": {
        "base_url": {"type": "string", "title": "URL"},
        "email": {"type": "string", "title": "Email"},
        "api_token": {"type": "string", "title": "Jeton API", "writeOnly": True},
    },
}
```

À l'exécution, le secret arrive **déchiffré** dans `config["credentials"]` (chiffré
Fernet au repos, jamais relu en clair par l'UI, jamais journalisé). Règle d'or : les
messages d'erreur (`401`/`403`) doivent être **actionnables sans exposer le secret**
(voir `sharepoint.py` / `confluence.py`).

---

## Enregistrement

Deux mécanismes cohabitent (`connectors/base.py`) :

1. **Repli statique interne** : les connecteurs livrés sont listés dans
   `_static_registry()` — toujours présents, même hors installation par entry point
   (tests, exécution depuis les sources).
2. **Entry points Python** (groupe `helixrag.connectors`) : un package tiers ajoute
   un connecteur sans toucher au cœur. Dans son `pyproject.toml` :

   ```toml
   [project.entry-points."helixrag.connectors"]
   static-pages = "mon_package.static_pages:StaticPagesConnector"
   ```

   Au chargement du registre, chaque entry point est instancié et indexé par `slug`
   (un `slug` en entry point surcharge le repli statique du même nom).

Le cœur expose `list_connectors()` et `get_connector(slug)`.

---

## Squelette complet copiable

Ci-dessous un connecteur **statique et autonome** (aucun service externe) qui
implémente le protocole complet. Il est fourni tel quel dans le dépôt à
`examples/connectors/static_pages.py` et **vérifié compilable et conforme au
protocole** (`isinstance(c, Connector) is True`). Copiez-le comme point de départ.

```python
"""Connecteur d'exemple « Pages statiques » — squelette pédagogique copiable."""

from __future__ import annotations

import hashlib
import re
from collections.abc import AsyncIterator
from typing import Any, ClassVar

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError

SLUG = "static-pages"


class StaticPagesConfigError(AppError):
    """Configuration invalide → 422 avec message lisible côté admin."""

    code = "source_config_invalid"
    status = 422
    default_message = "Configuration « Pages statiques » invalide"


def _pages(config: dict[str, Any]) -> list[dict[str, str]]:
    """Valide et renvoie la liste des pages déclarées dans la configuration."""
    raw = config.get("pages")
    if not isinstance(raw, list) or not raw:
        raise StaticPagesConfigError("Le champ « pages » (liste non vide) est requis.")
    pages: list[dict[str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise StaticPagesConfigError("Chaque page doit être un objet.")
        title = str(entry.get("title", "")).strip()
        body = str(entry.get("body", "")).strip()
        if not title:
            raise StaticPagesConfigError("Chaque page requiert un « title ».")
        pages.append({"title": title, "body": body})
    return pages


def _slug_for(title: str) -> str:
    """Chemin déterministe et stable d'une page (identité inter-sync)."""
    base = re.sub(r"[^a-zA-Z0-9._-]+", "-", title).strip("-").lower() or "page"
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:8]
    return f"{base[:80]}-{digest}.md"


def _markdown(page: dict[str, str]) -> bytes:
    parts = [f"# {page['title']}", ""]
    if page["body"]:
        parts.extend([page["body"], ""])
    return "\n".join(parts).encode("utf-8")


class StaticPagesConnector:
    """Connecteur statique complet. Instanciable sans argument (registre)."""

    slug: ClassVar[str] = SLUG
    title: ClassVar[str] = "Pages statiques"
    description: ClassVar[str] = "Ingérer une liste de pages markdown déclarées en configuration."
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["pages"],
        "properties": {
            "pages": {
                "type": "array",
                "title": "Pages",
                "items": {
                    "type": "object",
                    "required": ["title"],
                    "properties": {
                        "title": {"type": "string", "title": "Titre"},
                        "body": {"type": "string", "title": "Contenu markdown"},
                    },
                },
            }
        },
    }

    def _item(self, page: dict[str, str]) -> DiscoveredItem:
        return DiscoveredItem(
            path=_slug_for(page["title"]),
            data=_markdown(page),
            meta={"location": page["title"]},
        )

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        """Listing complet : une page = un DiscoveredItem."""
        for page in _pages(config):
            yield self._item(page)

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        """Octets d'un élément par son chemin (résolus à la volée ici)."""
        for page in _pages(config):
            if _slug_for(page["title"]) == path:
                return _markdown(page)
        raise AppError(f"Page introuvable : {path}")

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Delta par titre déjà vu. Les chemins ABSENTS d'un ``changes`` ultérieur
        sont considérés supprimés par le cœur → documents orphelins passés « removed ».
        """
        seen = set((cursor or {}).get("seen", []))
        items: list[DiscoveredItem] = []
        current: list[str] = []
        for page in _pages(config):
            item = self._item(page)
            current.append(item.path)
            if item.path not in seen:
                items.append(item)
        return items, {"seen": current}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        """v1 : la visibilité est portée par la collection de la source → aucun indice."""
        return {}
```

### Vérifier votre connecteur

```powershell
# Syntaxe
uv run python -c "import py_compile; py_compile.compile('examples/connectors/static_pages.py', doraise=True); print('OK')"

# Conformité au protocole (runtime_checkable)
uv run python -c "import sys; sys.path.insert(0, 'examples/connectors'); from static_pages import StaticPagesConnector; from helixrag_core.connectors.base import Connector; print(isinstance(StaticPagesConnector(), Connector))"
```

Les deux doivent afficher un succès (`OK`, `True`).
