from platform_backend.repositories.postgres import search_words


def test_search_splits_into_lower_case_words():
    assert search_words("Air Force 1 42") == ["air", "force", "1", "42"]
    assert search_words("  AIR   force ") == ["air", "force"]


def test_search_without_words_matches_nothing_extra():
    assert search_words(None) == []
    assert search_words("   ") == []
    assert len(search_words(" ".join(["w"] * 20))) == 8


def test_russian_and_kazakh_colours_search_as_catalog_english() -> None:
    assert search_words("New Balance 530 белые 42") == ["new", "balance", "530", "white", "42"]
    assert search_words("Nike Air Force 1 ақ") == ["nike", "air", "force", "1", "white"]
    assert search_words("Chuck 70 чёрные") == ["chuck", "70", "black"]
    assert search_words("Gazelle жасыл") == ["gazelle", "green"]
    # A word that only starts like a Kazakh stem is left alone.
    assert search_words("ақша") == ["ақша"]
