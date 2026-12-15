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

H = 'a' * 40
TITLE = 'North.Pier.S01E02.1080p'
EZ = dict(title=TITLE, hash=H.upper(), seeds='8', size_bytes='1000', season='1', episode='2')
BAY = dict(name=TITLE, info_hash=H, seeders='12', size='1000')

class Providers(u.TestCase):
    def test_projection(self):
        import sources as p
        get = Mock(return_value={'torrents':[EZ, {}, None, dict(EZ,hash='bad')]})
        rows = p.eztv(SHOW,1,2,get)
        self.assertEqual([(x.key,x.height,x.seeds) for x in rows], [(H,1080,8)])
        self.assertIn('imdb_id=123&', get.call_args.args[0])
        get.return_value = [BAY, dict(BAY,info_hash='0'*40), dict(BAY,seeders='?')]
        self.assertEqual([x.seeds for x in p.bay(SHOW,1,2,get)], [12])
        self.assertIn('North%20Pier%20S01', get.call_args.args[0])
        self.assertEqual(p.eztv(dict(SHOW,externals={}),1,2,get), [])
        with self.assertRaises(ValueError):
            p.bay(SHOW,1,2,lambda url: {'error':'denied'})

    def test_empty_vs_invalid(self):
        import sources as p
        sentinel = dict(name='No results returned', info_hash='0'*40, id='0')
        for rows in [[], [sentinel], [dict(BAY,name='Other.S01E02')]]:
            self.assertEqual(p.bay(SHOW,1,2,lambda _: rows), [])
        for rows in [[None,{}], [dict(BAY,name=TITLE+' '*600)], [dict(BAY,size='9'*400)],
                     [dict(BAY,seeders=10**100)], [dict(BAY,size=True)], [dict(BAY,seeders=2.5)]]:
            with self.assertRaises(ValueError):
                p.bay(SHOW,1,2,lambda _: rows)
        self.assertEqual(p.eztv(SHOW,1,2,lambda _: {'torrents_count':0}), [])
        with self.assertRaises(ValueError):
            p.eztv(SHOW,1,2,lambda _: {'torrents':[{}]})

    def test_metadata_conflicts(self):
        import sources as p
        get = Mock(return_value={'torrents':[dict(EZ,season='2'), dict(EZ,episode='20')]})
        self.assertEqual(p.eztv(SHOW,1,2,get), [])

    def test_pages(self):
        import sources as p
        page = {'torrents':[EZ]*100}
        get = Mock(return_value=page)
        self.assertEqual(len(p.eztv(SHOW,1,2,get)), 300)
        self.assertEqual([c.args[0][-6:] for c in get.call_args_list], ['page=1','page=2','page=3'])
        for failure in [TimeoutError(), {'torrents':[None]}]:
            with self.assertRaises(p.PartialResults) as caught:
                p.eztv(SHOW,1,2,Mock(side_effect=[page,failure]))
            self.assertEqual(len(caught.exception.rows), 100)
