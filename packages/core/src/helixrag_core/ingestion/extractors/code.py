"""Extracteur code — découpe par unité logique via tree-sitter (T027/US3, US2 support).

`tree-sitter-language-pack` fournit un parseur par langage (déduit de l'extension) ;
on émet un `CodeBlock` par fonction/classe/méthode de haut niveau (source du nœud,
`language`, `symbol`=nom, `path`=filename). Les nœuds conteneurs (namespace, corps de
classe) sont traversés pour faire remonter leurs membres comme blocs distincts. Les
imports/commentaires de tête forment un premier bloc « header ». Un fichier non
parsable, ou d'extension code non mappée, retombe sur un unique bloc du fichier entier.
"""

from __future__ import annotations

from typing import Any

from helixrag_core.ir import CodeBlock, DocumentIR, IRMetadata
from helixrag_core.models.document import DocType

# Extension → nom de langage tree-sitter-language-pack.
_LANG_BY_EXT: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
}

# Types de nœuds « définition » à émettre comme un CodeBlock, tous langages confondus.
_DEFINITION_KINDS = frozenset(
    {
        # python
        "function_definition",  # aussi c / cpp
        "class_definition",
        "decorated_definition",
        # js / ts / java
        "function_declaration",
        "class_declaration",
        "method_definition",
        "generator_function_declaration",
        "interface_declaration",
        "enum_declaration",
        "abstract_class_declaration",
        "method_declaration",
        "constructor_declaration",
        # go
        "type_declaration",
        # rust
        "function_item",
        "struct_item",
        "enum_item",
        "impl_item",
        "trait_item",
        "mod_item",
        # c / cpp
        "struct_specifier",
        "class_specifier",
        # csharp
        "record_declaration",
    }
)

# Conteneurs traversés pour faire remonter leurs membres (au lieu d'un bloc géant).
_CONTAINER_KINDS = frozenset(
    {
        "namespace_declaration",  # csharp
        "namespace_definition",  # cpp
        "declaration_list",  # csharp/cpp corps
        "class_body",  # java/ts
        "interface_body",
        "enum_body",
    }
)

# Enveloppes (js/ts) : émises comme bloc si elles contiennent une définition, le
# `export`/`default` restant dans le texte du bloc ; le symbole vient de l'intérieur.
_WRAPPER_KINDS = frozenset({"export_statement"})


class CodeExtractor:
    doc_type = DocType.CODE

    async def extract(
        self, data: bytes, filename: str, *, ml: object = None
    ) -> DocumentIR:
        source = data.decode("utf-8", errors="replace")
        ext = _ext(filename)
        language = _LANG_BY_EXT.get(ext)

        blocks = _parse(source, language, filename) if language else None
        if not blocks:
            # Langage inconnu, non parsable, ou aucun symbole : un seul bloc entier.
            blocks = [
                CodeBlock(
                    text=source,
                    language=language,
                    symbol=None,
                    path=filename,
                )
            ]

        return DocumentIR(
            metadata=IRMetadata(title=filename, mime_type="text/plain"),
            blocks=list(blocks),
        )


def _ext(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def _parse(source: str, language: str, filename: str) -> list[CodeBlock] | None:
    try:
        from tree_sitter_language_pack import get_parser

        parser: Any = get_parser(language)
        # Le binding Rust accepte directement une str et renvoie un Tree.
        tree: Any = parser.parse(source)
    except Exception:
        return None  # parseur indisponible ou erreur → repli fichier entier

    root_attr = tree.root_node
    root = root_attr() if callable(root_attr) else root_attr
    data = source.encode("utf-8")

    definitions: list[Any] = []
    _collect(root, definitions)
    if not definitions:
        return None

    blocks: list[CodeBlock] = []

    # Bloc d'en-tête : tout ce qui précède la 1re définition (imports/commentaires).
    first_start = _start(definitions[0])
    header = data[:first_start].decode("utf-8", errors="replace").strip()
    if header:
        blocks.append(
            CodeBlock(text=header, language=language, symbol=None, path=filename)
        )

    for node in definitions:
        text = data[_start(node):_end(node)].decode("utf-8", errors="replace")
        blocks.append(
            CodeBlock(
                text=text,
                language=language,
                symbol=_symbol(node, data),
                path=filename,
            )
        )
    return blocks


def _collect(node: Any, out: list[Any]) -> None:
    """Descend l'arbre : émet les définitions, traverse les conteneurs.

    Une définition (fonction/classe/…) est émise telle quelle sans descendre à
    l'intérieur (ses méthodes restent dans le corps de la classe). Un conteneur pur
    (namespace, declaration_list) est traversé pour surfacer ses membres.
    """
    for i in range(_child_count(node)):
        child = _child(node, i)
        kind = _kind(child)
        if kind in _DEFINITION_KINDS:
            out.append(child)
        elif kind in _WRAPPER_KINDS and _inner_definition(child) is not None:
            out.append(child)  # export_statement enveloppant une définition
        elif kind in _CONTAINER_KINDS:
            _collect(child, out)


def _inner_definition(node: Any) -> Any | None:
    """Retourne la 1re définition directement contenue (pour les enveloppes export)."""
    for i in range(_child_count(node)):
        child = _child(node, i)
        if _kind(child) in _DEFINITION_KINDS:
            return child
    return None


# ── Accès uniforme au binding tree-sitter (méthodes vs propriétés) ────────────


def _kind(node: Any) -> str:
    k = node.kind
    return str(k() if callable(k) else k)


def _child_count(node: Any) -> int:
    c = node.child_count
    return int(c() if callable(c) else c)


def _child(node: Any, i: int) -> Any:
    return node.child(i)


def _start(node: Any) -> int:
    s = node.start_byte
    return int(s() if callable(s) else s)


def _end(node: Any) -> int:
    e = node.end_byte
    return int(e() if callable(e) else e)


def _symbol(node: Any, data: bytes) -> str | None:
    # Enveloppe export : le nom est porté par la définition interne.
    if _kind(node) in _WRAPPER_KINDS:
        inner = _inner_definition(node)
        if inner is not None:
            node = inner
    name = node.child_by_field_name("name")
    if name is None:
        return None
    text = data[_start(name):_end(name)].decode("utf-8", errors="replace")
    return text or None
