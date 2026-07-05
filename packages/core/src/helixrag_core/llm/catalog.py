"""Catalogue de modèles (R6) — statique versionné + découverte Ollama dynamique.

Chaque entrée : id, provider, label, étiquettes qualité/vitesse, prix $/Mtok in/out
(indicatifs). La disponibilité (`available`) est calculée à l'usage selon les clés
configurées et le service Ollama (jamais stockée). Prix Ollama = 0 (local).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from helixrag_core.llm.providers import (
    PROVIDER_ANTHROPIC,
    PROVIDER_GEMINI,
    PROVIDER_OLLAMA,
    PROVIDER_OPENAI,
)

_TAGS_TIMEOUT = httpx.Timeout(3.0, connect=1.5)  # découverte locale : échec silencieux


@dataclass(frozen=True)
class ModelInfo:
    id: str
    provider: str
    label: str
    quality: str  # low | medium | high
    speed: str  # slow | medium | fast
    price_in: float  # $/Mtok entrée (0 = local)
    price_out: float  # $/Mtok sortie
    available: bool = False


# Catalogue statique (étiquettes indicatives, mises à jour manuellement).
STATIC_CATALOG: list[ModelInfo] = [
    ModelInfo(
        "claude-sonnet-4-5", PROVIDER_ANTHROPIC, "Claude Sonnet 4.5",
        "high", "medium", 3.0, 15.0,
    ),
    ModelInfo(
        "claude-haiku-4-5", PROVIDER_ANTHROPIC, "Claude Haiku 4.5",
        "medium", "fast", 1.0, 5.0,
    ),
    ModelInfo("gpt-4o", PROVIDER_OPENAI, "GPT-4o", "high", "medium", 2.5, 10.0),
    ModelInfo("gpt-4o-mini", PROVIDER_OPENAI, "GPT-4o mini", "medium", "fast", 0.15, 0.6),
    ModelInfo("gemini-2.0-flash", PROVIDER_GEMINI, "Gemini 2.0 Flash", "medium", "fast", 0.1, 0.4),
    ModelInfo("gemini-1.5-pro", PROVIDER_GEMINI, "Gemini 1.5 Pro", "high", "medium", 1.25, 5.0),
]


def price_of(model_id: str) -> tuple[float, float]:
    """Prix (in, out) $/Mtok pour un modèle du catalogue statique, sinon (0, 0)."""
    for m in STATIC_CATALOG:
        if m.id == model_id:
            return m.price_in, m.price_out
    return 0.0, 0.0


def is_paid_model(model_id: str) -> bool:
    """Un modèle est PAYANT si son prix entrée ou sortie est > 0 (catalogue statique).

    Les modèles absents du catalogue (Ollama local, modèles inconnus) coûtent 0 par
    construction → jamais payants → jamais bloqués par le quota (constitution I, R2).
    """
    price_in, price_out = price_of(model_id)
    return price_in > 0.0 or price_out > 0.0


def provider_of(model_id: str) -> str:
    """Fournisseur d'un modèle du catalogue statique, sinon « autre » (006, R1).

    Sert au regroupement analytique des coûts par fournisseur : les modèles hors
    catalogue (Ollama local, modèles personnalisés) sont agrégés sous « autre »."""
    for m in STATIC_CATALOG:
        if m.id == model_id:
            return m.provider
    return "autre"


def estimate_cost_usd(model_id: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = price_of(model_id)
    return (input_tokens / 1_000_000) * price_in + (output_tokens / 1_000_000) * price_out


# Taille de paramètres détectable dans un nom Ollama : « 7b », « 70b », « 1.5b »,
# « 480b », « 3.8b »… (insensible à la casse, en milliards de paramètres).
_PARAM_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*b\b", re.IGNORECASE)


def _param_billions(name: str) -> float | None:
    """Nombre de milliards de paramètres déduit du nom, ou None si indétectable."""
    matches = _PARAM_SIZE_RE.findall(name)
    if not matches:
        return None
    # Le plus grand nombre « xB » du nom (ex. « llama3.1:8b-instruct-q4 » → 8).
    return max(float(m) for m in matches)


def _ollama_sort_key(m: ModelInfo) -> tuple[int, float, str]:
    """Tri Ollama : par taille de paramètres croissante si détectable, sinon
    alphabétique (les tailles connues d'abord). Le frontend présélectionne le
    premier local — on veut le plus petit/rapide (ex. qwen2.5:7b avant llama3.3:70b)."""
    size = _param_billions(m.id)
    if size is None:
        return (1, 0.0, m.id.lower())
    return (0, size, m.id.lower())


async def discover_ollama_models(ollama_url: str) -> list[ModelInfo]:
    """Modèles Ollama installés (`/api/tags`). Échec silencieux → liste vide (R3)."""
    try:
        async with httpx.AsyncClient(timeout=_TAGS_TIMEOUT) as client:
            resp = await client.get(f"{ollama_url.rstrip('/')}/api/tags")
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        return []
    models: list[ModelInfo] = []
    for entry in data.get("models", []):
        name = entry.get("name")
        if not name:
            continue
        size_gb = (entry.get("size") or 0) / 1e9
        speed = "fast" if size_gb < 5 else "medium" if size_gb < 20 else "slow"
        models.append(
            ModelInfo(
                id=name,
                provider=PROVIDER_OLLAMA,
                label=f"{name} (local)",
                quality="medium",
                speed=speed,
                price_in=0.0,
                price_out=0.0,
                available=True,
            )
        )
    return models


async def build_catalog(
    *, configured_providers: set[str], ollama_url: str
) -> list[ModelInfo]:
    """Catalogue complet : statique (available selon clés) + Ollama découvert.

    `configured_providers` = providers cloud dont une clé est enregistrée.
    """
    catalog = [
        ModelInfo(
            id=m.id, provider=m.provider, label=m.label, quality=m.quality,
            speed=m.speed, price_in=m.price_in, price_out=m.price_out,
            available=m.provider in configured_providers,
        )
        for m in STATIC_CATALOG
    ]
    # Ollama triés du plus petit au plus grand (param count), sinon alphabétique.
    ollama = sorted(await discover_ollama_models(ollama_url), key=_ollama_sort_key)
    catalog.extend(ollama)
    return catalog
