"""Support explicit unittest invocation without duplicating discovered tests."""


def load_tests(loader, tests, pattern):
    if pattern is None:
        return loader.loadTestsFromNames(["tests.test_settings"])
    return tests
