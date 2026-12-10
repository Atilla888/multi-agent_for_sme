from platform_backend.channels.inbox import without_greeting


def test_ongoing_chat_reply_drops_leading_greeting() -> None:
    assert without_greeting("Здравствуйте! Чем могу помочь?") == "Чем могу помочь?"
    assert without_greeting("Здравствуйте, у нас есть 42 размер.") == "У нас есть 42 размер."
    assert without_greeting("Hello! Sure.") == "Sure."


def test_reply_without_greeting_or_only_greeting_is_kept() -> None:
    assert without_greeting("Да, есть в наличии.") == "Да, есть в наличии."
    assert without_greeting("Здравствуйте!") == "Здравствуйте!"
