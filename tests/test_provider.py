import unittest

from provider.text_fitter import TextFitterProvider


class TextFitterProviderTests(unittest.TestCase):
    def test_credentials_validation_is_a_noop(self):
        provider = TextFitterProvider.__new__(TextFitterProvider)

        self.assertIsNone(provider._validate_credentials({}))
        self.assertIsNone(provider._validate_credentials({"unexpected": "ignored"}))


if __name__ == "__main__":
    unittest.main()
