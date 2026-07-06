"""Communautés Louvain de la projection (inspiré Graphify) — déterminisme + forme.

Le calcul est purement structurel (networkx, seed fixe) : deux triangles reliés
par un pont doivent se séparer en deux communautés, le même graphe doit produire
la même numérotation à chaque appel, et un nœud isolé garde sa propre communauté.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from helixrag_core.graph.communities import assign_communities


@dataclass(frozen=True)
class _Edge:
    src: uuid.UUID
    dst: uuid.UUID
    weight: float = 1.0


def _ids(n: int) -> list[uuid.UUID]:
    # UUIDs stables pour un test reproductible.
    return [uuid.UUID(int=i + 1) for i in range(n)]


def test_two_triangles_bridge_split() -> None:
    a, b, c, d, e, f = _ids(6)
    edges = [
        _Edge(a, b), _Edge(b, c), _Edge(c, a),  # triangle 1
        _Edge(d, e), _Edge(e, f), _Edge(f, d),  # triangle 2
        _Edge(c, d, weight=0.1),                # pont faible
    ]
    membership = assign_communities([a, b, c, d, e, f], edges)
    assert len(membership) == 6
    assert membership[a] == membership[b] == membership[c]
    assert membership[d] == membership[e] == membership[f]
    assert membership[a] != membership[d]


def test_deterministic_numbering() -> None:
    nodes = _ids(6)
    a, b, c, d, e, f = nodes
    edges = [
        _Edge(a, b), _Edge(b, c), _Edge(c, a),
        _Edge(d, e), _Edge(e, f), _Edge(f, d),
    ]
    first = assign_communities(nodes, edges)
    second = assign_communities(list(reversed(nodes)), list(reversed(edges)))
    assert first == second


def test_isolated_node_gets_own_community() -> None:
    a, b, lonely = _ids(3)
    membership = assign_communities([a, b, lonely], [_Edge(a, b)])
    assert membership[a] == membership[b]
    assert membership[lonely] != membership[a]


def test_empty_graph() -> None:
    assert assign_communities([], []) == {}
