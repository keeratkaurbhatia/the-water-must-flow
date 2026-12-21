from pathlib import Path


def test_web_placeholder_page_exists() -> None:
    assert Path("web/src/App.tsx").is_file()
