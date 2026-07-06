"""Détection de communautés sur la projection autorisée (inspiré de Graphify).

Louvain (networkx, pur Python) sur le sous-graphe DÉJÀ filtré par permissions :
la communauté est calculée après le cloisonnement R1, jamais sur le graphe
global — deux utilisateurs aux droits différents voient des communautés
calculées sur leurs sous-graphes respectifs.

Déterminisme : seed fixe + numérotation stable (taille décroissante puis plus
petit id) — le même sous-graphe produit toujours les mêmes numéros, donc les
mêmes couleurs à l'écran d'un rafraîchissement à l'autre.

Échelle labo (≤ 400 nœuds servis) : quelques millisecondes.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Protocol

import networkx as nx

_SEED = 42


class _HasEndpoints(Protocol):
    # Propriétés lecture seule : accepte les dataclasses gelés (GraphEdgeOut).
    @property
    def src(self) -> uuid.UUID: ...
    @property
    def dst(self) -> uuid.UUID: ...
    @property
    def weight(self) -> float: ...


def assign_communities(
    node_ids: Sequence[uuid.UUID], edges: Sequence[_HasEndpoints]
) -> dict[uuid.UUID, int]:
    """Attribue un numéro de communauté à chaque nœud (Louvain pondéré).

    Les nœuds isolés (sans arête) reçoivent chacun leur propre communauté,
    numérotée après les vraies communautés.
    """
    if not node_ids:
        return {}

    graph: nx.Graph[uuid.UUID] = nx.Graph()
    graph.add_nodes_from(node_ids)
    for edge in edges:
        # Arêtes parallèles (mentions + co_occurs) : les poids s'additionnent.
        if graph.has_edge(edge.src, edge.dst):
            graph[edge.src][edge.dst]["weight"] += edge.weight
        else:
            graph.add_edge(edge.src, edge.dst, weight=edge.weight)

    communities = nx.community.louvain_communities(graph, weight="weight", seed=_SEED)
    # Numérotation stable : grosses communautés d'abord, départage par plus petit id.
    ordered = sorted(communities, key=lambda c: (-len(c), min(str(n) for n in c)))
    return {node: index for index, members in enumerate(ordered) for node in members}
