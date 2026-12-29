from core.inline import (
    BotAPIError,
    BotClient,
    BotFactory,
    BotFactoryError,
    BotRecord,
    BotRegistry,
    InlineEngine,
    InlineEngineError,
    InlineManager,
    InlineManagerError,
)


def test_public_exports():
    expected = {
        "BotAPIError",
        "BotClient",
        "BotFactory",
        "BotFactoryError",
        "BotRecord",
        "BotRegistry",
        "InlineEngine",
        "InlineEngineError",
        "InlineManager",
        "InlineManagerError",
    }

    import core.inline as inline

    assert set(inline.__all__) == expected


def test_public_classes_are_importable():
    assert BotAPIError.__name__ == "BotAPIError"
    assert BotClient.__name__ == "BotClient"
    assert BotFactory.__name__ == "BotFactory"
    assert BotFactoryError.__name__ == "BotFactoryError"
    assert BotRecord.__name__ == "BotRecord"
    assert BotRegistry.__name__ == "BotRegistry"
    assert InlineEngine.__name__ == "InlineEngine"
    assert InlineEngineError.__name__ == "InlineEngineError"
    assert InlineManager.__name__ == "InlineManager"
    assert InlineManagerError.__name__ == "InlineManagerError"


def test_public_imports_are_same_objects():
    from core.inline.manager import (
        InlineManager as DirectInlineManager,
    )

    from core.inline.engine import (
        InlineEngine as DirectInlineEngine,
    )

    assert InlineManager is DirectInlineManager
    assert InlineEngine is DirectInlineEngine