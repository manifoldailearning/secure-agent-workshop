def pytest_ignore_collect(collection_path, config):
    """Keep the live Gemini session out of `pytest -q`. Running the file directly still collects it."""
    if collection_path.name != "test_live_gemini.py":
        return False
    return not any("test_live_gemini.py" in arg for arg in config.args)
