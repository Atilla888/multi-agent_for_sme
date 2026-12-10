from platform_backend.repositories.postgres import search_words


def test_search_splits_into_lower_case_words():
    assert search_words("Air Force 1 42") == ["air", "force", "1", "42"]
    assert search_words("  AIR   force ") == ["air", "force"]


def test_search_without_words_matches_nothing_extra():
    assert search_words(None) == []
    assert search_words("   ") == []
    assert len(search_words(" ".join(["w"] * 20))) == 8
