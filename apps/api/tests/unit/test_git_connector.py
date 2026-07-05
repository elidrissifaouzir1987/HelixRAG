"""Connecteur Git — delta par commit (US3, T027, SC-006).

Dépôt fixture créé dans le test (git init + commits via GitPython) avec des
fichiers .md/.txt (pas de dépendance à l'extracteur code). Un commit qui touche
2 fichiers sur beaucoup ne produit que 2 items dans changes() — le connecteur est
testé directement (pas d'API) pour mesurer précisément le delta.
"""

from __future__ import annotations

from pathlib import Path

from git import Actor, Repo

from helixrag_core.connectors.git import GitConnector

_ACTOR = Actor("Test", "test@example.com")


def _init_repo(path: Path, n_files: int = 20) -> Repo:
    repo = Repo.init(path)
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "Test")
        cw.set_value("user", "email", "test@example.com")
    for i in range(n_files):
        (path / f"doc_{i:03d}.md").write_text(f"# Doc {i}\n\nContenu {i}.", encoding="utf-8")
    repo.index.add([f"doc_{i:03d}.md" for i in range(n_files)])
    repo.index.commit("initial", author=_ACTOR, committer=_ACTOR)
    return repo


def _config(repo_path: Path, source_id: str, cache: Path) -> dict:
    return {
        "url": str(repo_path),
        "_source_id": source_id,
        "_git_cache_root": str(cache),
    }


async def test_discover_lists_head_files(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()
    _init_repo(origin, n_files=5)
    connector = GitConnector()
    config = _config(origin, "s1", tmp_path / "cache")

    items = [item async for item in connector.discover(config)]
    assert len(items) == 5
    assert all(item.path.endswith(".md") for item in items)


async def test_changes_only_touched_files_sc006(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()
    repo = _init_repo(origin, n_files=200)
    connector = GitConnector()
    config = _config(origin, "s2", tmp_path / "cache")

    # Première synchro : amorçage complet + curseur SHA.
    items, cursor = await connector.changes(config, None)
    assert len(items) == 200
    assert "sha" in cursor

    # Commit touchant SEULEMENT 2 fichiers sur 200.
    (origin / "doc_010.md").write_text("# Doc 10\n\nModifié.", encoding="utf-8")
    (origin / "doc_150.md").write_text("# Doc 150\n\nModifié.", encoding="utf-8")
    repo.index.add(["doc_010.md", "doc_150.md"])
    repo.index.commit("touch 2", author=_ACTOR, committer=_ACTOR)

    # Delta : exactement 2 items (SC-006).
    items2, cursor2 = await connector.changes(config, cursor)
    changed = {item.path for item in items2}
    assert changed == {"doc_010.md", "doc_150.md"}
    assert cursor2["sha"] != cursor["sha"]


async def test_changes_detects_deletion(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()
    repo = _init_repo(origin, n_files=3)
    connector = GitConnector()
    config = _config(origin, "s3", tmp_path / "cache")

    _items, cursor = await connector.changes(config, None)

    (origin / "doc_001.md").unlink()
    repo.index.remove(["doc_001.md"])
    repo.index.commit("delete one", author=_ACTOR, committer=_ACTOR)

    items, _cursor2 = await connector.changes(config, cursor)
    assert len(items) == 1
    assert items[0].path == "doc_001.md"
    assert items[0].meta.get("deleted") is True


async def test_cursor_summary_is_short_sha(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()
    _init_repo(origin, n_files=1)
    connector = GitConnector()
    config = _config(origin, "s4", tmp_path / "cache")
    _items, cursor = await connector.changes(config, None)
    summary = GitConnector.cursor_summary(cursor)
    assert summary is not None and len(summary) == 8
