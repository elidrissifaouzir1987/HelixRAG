"""Extraction d'entités locale, sans LLM (T003, FR-010).

Amorce le graphe sans clé API (constitution I, spec US4). Volontairement simple :

- noms propres RÉCURRENTS : tokens capitalisés apparaissant ≥ `min_count` fois ;
- bigrammes capitalisés (« Jean Dupont », « Projet Omniscia ») : deux tokens
  capitalisés consécutifs, comptés comme une entité composée ;
- filtrage des mots vides FR/EN basiques et des tokens capitalisés uniquement
  parce qu'ils débutent une phrase (heuristique : un token est « propre » s'il
  apparaît capitalisé ailleurs qu'en début de phrase, ou s'il est récurrent).

Toutes les entités extraites sont de type `EntityKind.OTHER` (la spec réserve le
typage fiable au LLM). La sortie est une liste de candidats dédupliqués par forme
normalisée, avec leur nombre d'occurrences.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from helixrag_core.models.entity import EntityKind

# Mots vides FR/EN fréquents qui apparaissent souvent capitalisés en début de
# phrase — on ne veut jamais en faire des entités.
_STOPWORDS: frozenset[str] = frozenset(
    {
        # FR
        "le", "la", "les", "un", "une", "des", "de", "du", "et", "ou", "mais",
        "donc", "or", "ni", "car", "ce", "cet", "cette", "ces", "il", "elle",
        "ils", "elles", "nous", "vous", "on", "je", "tu", "se", "sa", "son",
        "ses", "leur", "leurs", "au", "aux", "dans", "sur", "sous", "par",
        "pour", "avec", "sans", "en", "que", "qui", "quoi", "dont", "où",
        "quand", "comme", "si", "ne", "pas", "plus", "moins", "très", "cependant",
        "ainsi", "alors", "aussi", "toutefois", "puis", "ensuite", "enfin",
        "d'abord", "chaque", "tout", "tous", "toute", "toutes", "être", "avoir",
        "cela", "ceci", "afin", "lors", "selon", "entre", "après", "avant",
        # EN (« or » et « on » sont déjà dans la section FR → non répétés)
        "the", "an", "and", "but", "so", "for", "nor", "yet",
        "this", "that", "these", "those", "it", "he", "she", "they", "we",
        "you", "i", "his", "her", "its", "their", "our", "in", "at",
        "by", "to", "of", "with", "without", "from", "as", "if", "then",
        "when", "where", "which", "who", "whom", "while", "because", "however",
        "therefore", "thus", "also", "moreover", "furthermore", "finally",
        "each", "all", "every", "some", "any", "no", "not", "is", "are", "was",
        "were", "be", "been", "there", "here",
    }
)

# Un « token capitalisé » : première lettre majuscule unicode, reste minuscule ou
# tiret/apostrophe interne (ex. « Jean-Paul », « O'Brien »). Chiffres exclus. La
# classe accepte les deux apostrophes : droite ASCII et typographique (U+2019).
_APOSTROPHES = "'" + chr(0x2019)
_TOKEN_RE = re.compile(
    rf"[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ{_APOSTROPHES}\-]*", re.UNICODE
)
# Frontière de phrase pour repérer les tokens purement « début de phrase ».
_SENTENCE_SPLIT_RE = re.compile(r"[.!?…\n]+")

_MIN_LEN = 2  # un token d'une seule lettre n'est jamais une entité


@dataclass(frozen=True)
class EntityCandidate:
    """Candidat entité extrait heuristiquement (toujours kind OTHER)."""

    name: str
    normalized: str
    kind: EntityKind
    count: int


def _normalize(name: str) -> str:
    """Normalisation cohérente avec l'enricher (`name.strip().lower()`).

    On borne au strip+lower pour rester ALIGNÉ avec `enricher._normalize` : deux
    entités de même forme (heuristique et LLM) doivent fusionner sur (normalized,
    kind). Les accents sont conservés (« Éric » ≠ « Eric » est acceptable en v1).
    """
    return name.strip().lower()


def _strip_accents_lower(text: str) -> str:
    """Casse-accent insensible pour COMPARER un token à la liste de stopwords."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _is_stopword(token: str) -> bool:
    return _strip_accents_lower(token) in _STOPWORDS


def _sentence_boundary_ends(text: str) -> list[int]:
    """Positions (offset) juste après une ponctuation de fin de phrase."""
    return [0, *(m.end() for m in _SENTENCE_SPLIT_RE.finditer(text))]


def _is_sentence_initial(token_start: int, boundaries: list[int], text: str) -> bool:
    """Un token débute une phrase si SEULS des espaces le séparent de la dernière
    frontière de phrase (la ponctuation peut être suivie d'espaces avant le mot)."""
    # Dernière frontière ≤ token_start.
    last = 0
    for b in boundaries:
        if b <= token_start:
            last = b
        else:
            break
    return text[last:token_start].strip() == ""


def extract_entities(text: str, *, min_count: int = 2) -> list[EntityCandidate]:
    """Extrait des candidats entités d'un texte (noms propres récurrents + bigrammes).

    Un token capitalisé compte comme candidat s'il est RÉCURRENT (≥ min_count) OU
    s'il apparaît au moins une fois HORS début de phrase (signal de nom propre).
    Les bigrammes de deux tokens capitalisés consécutifs (hors début-de-phrase
    pour le second) sont comptés comme une entité composée. Retour trié par
    occurrences décroissantes puis forme.
    """
    if not text:
        return []

    boundaries = _sentence_boundary_ends(text)
    matches = list(_TOKEN_RE.finditer(text))

    unigram_counts: Counter[str] = Counter()  # normalized -> count
    unigram_display: dict[str, str] = {}  # normalized -> forme d'origine
    # Un token est « propre » (nom propre plausible) s'il apparaît hors début de
    # phrase au moins une fois.
    proper: set[str] = set()

    for match in matches:
        token = match.group(0)
        if len(token) < _MIN_LEN or _is_stopword(token):
            continue
        norm = _normalize(token)
        unigram_counts[norm] += 1
        unigram_display.setdefault(norm, token)
        if not _is_sentence_initial(match.start(), boundaries, text):
            proper.add(norm)

    # Bigrammes : deux tokens capitalisés consécutifs (séparés par un seul espace
    # ou tiret), le second n'étant pas un début de phrase.
    bigram_counts: Counter[str] = Counter()
    bigram_display: dict[str, str] = {}
    for first, second in pairwise(matches):
        gap = text[first.end() : second.start()]
        if gap.strip(" -") != "" or len(gap) > 3:
            # Séparateur admis = espace(s) et/ou tiret(s) ASCII, court ; toute
            # autre ponctuation entre les deux tokens coupe le bigramme.
            continue
        if _is_sentence_initial(second.start(), boundaries, text):
            continue
        t1, t2 = first.group(0), second.group(0)
        if len(t1) < _MIN_LEN or len(t2) < _MIN_LEN:
            continue
        if _is_stopword(t1) or _is_stopword(t2):
            continue
        display = f"{t1} {t2}"
        norm = _normalize(display)
        bigram_counts[norm] += 1
        bigram_display.setdefault(norm, display)

    candidates: dict[str, EntityCandidate] = {}

    # Bigrammes d'abord : un bigramme récurrent OU vu ≥1 fois est retenu (deux
    # capitales consécutives hors début de phrase est un signal fort).
    for norm, count in bigram_counts.items():
        candidates[norm] = EntityCandidate(
            name=bigram_display[norm], normalized=norm,
            kind=EntityKind.OTHER, count=count,
        )

    # Unigrammes : retenus si récurrents (≥ min_count) ou « propres ». On saute
    # les unigrammes déjà couverts EXACTEMENT par un bigramme identique.
    for norm, count in unigram_counts.items():
        if norm in candidates:
            continue
        if count >= min_count or norm in proper:
            candidates[norm] = EntityCandidate(
                name=unigram_display[norm], normalized=norm,
                kind=EntityKind.OTHER, count=count,
            )

    return sorted(
        candidates.values(), key=lambda c: (-c.count, c.normalized)
    )
