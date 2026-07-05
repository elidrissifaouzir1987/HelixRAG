"""Tri du catalogue Ollama (polish T026) : du plus petit au plus grand modèle.

Le frontend présélectionne le premier modèle local : on veut le plus petit/rapide
en tête (qwen2.5:7b avant llama3.3:70b) pour éviter un défaut trop lent sur 32 Go.
"""

from __future__ import annotations

import pytest

from helixrag_core.llm.catalog import _ollama_sort_key, _param_billions


def test_param_billions_detection() -> None:
    assert _param_billions("qwen2.5:7b") == 7.0
    assert _param_billions("llama3.3:70b") == 70.0
    assert _param_billions("gemma2:2b") == 2.0
    assert _param_billions("phi3:3.8b") == 3.8
    assert _param_billions("llama3.1:8b-instruct-q4_0") == 8.0
    assert _param_billions("qwen2.5-coder:latest") is None
    assert _param_billions("mistral-nemo") is None


def test_ollama_sort_smallest_first() -> None:
    from helixrag_core.llm.catalog import ModelInfo
    from helixrag_core.llm.providers import PROVIDER_OLLAMA

    def m(name: str) -> ModelInfo:
        return ModelInfo(name, PROVIDER_OLLAMA, name, "medium", "fast", 0.0, 0.0, True)

    names = ["llama3.3:70b", "zephyr:latest", "qwen2.5:7b", "gemma2:2b", "alpha:latest"]
    ordered = [x.id for x in sorted((m(n) for n in names), key=_ollama_sort_key)]
    # Tailles connues d'abord, croissantes : 2b, 7b, 70b ; puis alphabétique.
    assert ordered == [
        "gemma2:2b", "qwen2.5:7b", "llama3.3:70b", "alpha:latest", "zephyr:latest"
    ]


@pytest.mark.asyncio
async def test_build_catalog_sorts_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    from helixrag_core.llm import catalog as cat
    from helixrag_core.llm.catalog import ModelInfo, build_catalog
    from helixrag_core.llm.providers import PROVIDER_OLLAMA

    async def fake_discover(_url: str) -> list[ModelInfo]:
        return [
            ModelInfo("llama3.3:70b", PROVIDER_OLLAMA, "l", "medium", "slow", 0, 0, True),
            ModelInfo("qwen2.5:7b", PROVIDER_OLLAMA, "q", "medium", "fast", 0, 0, True),
        ]

    monkeypatch.setattr(cat, "discover_ollama_models", fake_discover)
    catalog = await build_catalog(configured_providers=set(), ollama_url="http://x")
    ollama = [m.id for m in catalog if m.provider == PROVIDER_OLLAMA]
    assert ollama == ["qwen2.5:7b", "llama3.3:70b"]
