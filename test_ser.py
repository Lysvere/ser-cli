import unittest as u
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

SHOW = {'id': 7, 'name': 'North Pier', 'premiered': '2020-02-01',
        'externals': {'imdb': 'tt0000123'}}

class Catalog(u.TestCase):
    def test_identity(self):
        import catalog as c
        get = Mock(return_value=[{'show': SHOW}, {'show': SHOW}])
        self.assertEqual(c.shows('A & B', get), [SHOW])
        self.assertTrue(get.call_args.args[0].endswith('?q=A+%26+B'))
        c.shows(None, get)
        self.assertTrue(get.call_args.args[0].endswith('/schedule?country=US'))
    def test_limit(self):
        import catalog as c
        with patch('catalog.urlopen') as op:
            op.return_value.__enter__.return_value.read.return_value = b'x' * 4000001
            with self.assertRaisesRegex(ValueError, 'too large'):
                c.fetch('https://example.invalid')
