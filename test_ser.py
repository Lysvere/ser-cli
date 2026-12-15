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
            op.return_value.__enter__.return_value.read.assert_called_once_with(4000001)

class Episodes(u.TestCase):
    def test_order(self):
        import catalog as c
        rows = [dict(season=s, number=e, airstamp=t, name='Pilot') for s,e,t in
                [(2,1,'2020-01-02T00:00:00Z'),(1,None,None),(1,2,'2020-01-01T00:00:00Z'),
                 (1,3,'2099-01-01T00:00:00Z'),(1,4,'bad')]]
        get = Mock(return_value=rows)
        self.assertEqual(c.episodes(7, get, 1700000000), [(1,2,'Pilot'),(2,1,'Pilot')])
        get.assert_called_once_with('https://api.tvmaze.com/shows/7/episodes')

class Match(u.TestCase):
    def test_exact(self):
        from sources import match
        for label in ['North.Pier.S01E02.1080p','North Pier 2020 S1E2']:
            self.assertEqual(match(label, SHOW, 1, 2), 'episode')
        self.assertEqual(match('North.Pier.S01.COMPLETE', SHOW, 1, 2), 'pack')
        for label in ['North.Pier.S01E020','North.Pier.S02E02','North.Pier.UK.S01E02',
                      'North.Pier.2018.S01E02','North.Pier.S01E02E03','North.Pier.S01E02-03',
                      'North.Pier.S01E02.sample','North.Pier.S01.E03']:
            self.assertIsNone(match(label, SHOW, 1, 2), label)

    def test_conflicts(self):
        from sources import match
        for tags in ['S01E02.S02E03','S01-S02','S01E02.S02','S01.S01E03',
                     'S01E02.1x03','S01E02.E03E04','S01-03','S01E02-03', 'S'+'9'*5000]:
            self.assertIsNone(match('North Pier '+tags, SHOW, 1, 2), tags)
        self.assertEqual(match('North Pier S01E02-1080p', SHOW, 1, 2), 'episode')
