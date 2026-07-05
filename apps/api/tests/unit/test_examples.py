"""Anti-drift du squelette de connecteur documenté (006, plan R4).

docs/connecteurs.md embarque `examples/connectors/static_pages.py` comme modèle
copiable : ce test garantit qu'il reste importable et conforme au protocole
`Connector` réel — un refactor du protocole qui le casserait est détecté en CI.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from helixrag_core.connectors.base import Connector

_SKELETON = (
    Path(__file__).resolve().parents[4] / "examples" / "connectors" / "static_pages.py"
)


def test_connector_skeleton_imports_and_conforms() -> None:
    assert _SKELETON.is_file(), _SKELETON
    spec = importlib.util.spec_from_file_location("static_pages_example", _SKELETON)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    connector = module.StaticPagesConnector()
    assert isinstance(connector, Connector)
