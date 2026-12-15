"""Support explicit unittest invocation without duplicating discovered tests."""


def load_tests(loader, tests, pattern):
    if pattern is None:
        return loader.loadTestsFromNames(
            [
                "tests.test_catalog",
                "tests.test_matching",
                "tests.test_sources",
                "tests.test_swarm",
                "tests.test_bridge",
                "tests.test_history",
                "tests.test_mpv",
                "tests.test_playback",
                "tests.test_ui",
                "tests.test_diagnostics",
            ]
        )
    return tests
