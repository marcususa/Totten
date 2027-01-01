import json
from dataclasses import dataclass
from pathlib import Path

from core.db_backend import connect_db, get_db_path, table_exists


CATALOG_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ECO_LIST_PATH = CATALOG_ROOT / "pgn" / "eco" / "eco_list.json"


@dataclass(frozen=True)
class EcoCandidate:
    opening: str
    variation: str
    eco: str


@dataclass(frozen=True)
class EcoCatalogResult:
    candidate: EcoCandidate
    represented: bool


def load_eco_candidates(eco_list_path=DEFAULT_ECO_LIST_PATH):
    with open(eco_list_path, "r", encoding="utf-8") as eco_file:
        eco_list = json.load(eco_file)

    if not isinstance(eco_list, dict):
        raise ValueError("ECO list must contain an object of openings")

    candidates = []
    seen = set()
    for opening, variations in eco_list.items():
        if not isinstance(variations, dict):
            raise ValueError(f"ECO entry for {opening!r} must contain variations")
        for variation, ecos in variations.items():
            if not isinstance(ecos, list):
                raise ValueError(f"ECO entry for {opening!r} / {variation!r} must contain a list")
            for eco in ecos:
                candidate = EcoCandidate(str(opening).strip(), str(variation).strip(), str(eco).strip())
                if candidate not in seen:
                    candidates.append(candidate)
                    seen.add(candidate)
    return candidates


def _normalize_name(value):
    normalized = (value or "").strip().casefold()
    return "" if normalized == "main line" else normalized


def _normalize_candidate(candidate):
    return (
        candidate.eco.strip().upper(),
        _normalize_name(candidate.opening),
        _normalize_name(candidate.variation),
    )


def check_eco_catalog(eco_list_path=DEFAULT_ECO_LIST_PATH, db_path=None):
    """Return ECO candidates with an exact matching catalog header, without counts."""
    candidates = load_eco_candidates(eco_list_path)
    active_db_path = Path(db_path) if db_path is not None else get_db_path(CATALOG_ROOT)
    if not active_db_path.exists():
        raise FileNotFoundError(f"Catalog database not found: {active_db_path}")

    con = connect_db(active_db_path, read_only=True)
    try:
        if not table_exists(con, "catalog_headers"):
            raise ValueError(f"Catalog table not found in database: {active_db_path}")
        rows = con.execute("SELECT eco, opening, variation FROM catalog_headers").fetchall()
    finally:
        con.close()

    catalog_entries = {
        (str(eco or "").strip().upper(), _normalize_name(opening), _normalize_name(variation))
        for eco, opening, variation in rows
    }
    return [
        EcoCatalogResult(candidate, _normalize_candidate(candidate) in catalog_entries)
        for candidate in candidates
    ]


def main():
    for result in check_eco_catalog():
        status = "FOUND" if result.represented else "NOT FOUND"
        candidate = result.candidate
        print(f"{status}\t{candidate.eco}\t{candidate.opening}\t{candidate.variation}")


if __name__ == "__main__":
    main()