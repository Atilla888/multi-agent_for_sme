"""The model behind a product name: what is left once the colour and the size are taken off."""

import pytest

from platform_backend.domain.catalog import product_model


@pytest.mark.parametrize(
    ("name", "model"),
    [
        # Names without commas: the live catalogue.
        ("New Balance 1906R White EU 42", "New Balance 1906R"),
        ("New Balance 9060 White/Black EU 38", "New Balance 9060"),
        ("Nike Air Force 1 '07 Green EU 40", "Nike Air Force 1 '07"),
        ("On Cloud 5 Brown EU 42.5", "On Cloud 5"),
        ("Vans Old Skool Black 42", "Vans Old Skool"),
        ("Nike Tech Fleece Black XL", "Nike Tech Fleece"),
        # "Light" is part of the model, "Off White" is a colour.
        ("Adidas Ultraboost Light Red/White EU 45", "Adidas Ultraboost Light"),
        ("Nike Dunk Low Off White EU 41", "Nike Dunk Low"),
        # Names with commas: CSV uploads.
        ("Nike AF1, белые, размер 42", "Nike AF1"),
        ("Nike Dunk Low, 42", "Nike Dunk Low"),
        ("Nike Dunk Low White, 42", "Nike Dunk Low"),
        # Names with a characteristic in brackets: 1C.
        ("Кроссовки Nike Air Max 90 (42, белый)", "Кроссовки Nike Air Max 90"),
        ("Кеды Vans (для детей)", "Кеды Vans (для детей)"),
    ],
)
def test_colour_and_size_are_not_part_of_the_model(name, model):
    assert product_model(name) == model


@pytest.mark.parametrize("name", ["Nike Air Max 90", "Nike Pegasus 41", "Adidas SL 72", "White", "Шнурки", "EU 42"])
def test_a_number_or_colour_that_is_the_name_itself_stays(name):
    assert product_model(name) == name
