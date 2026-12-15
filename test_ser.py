from ser_cli import __main__ as cli, terminal
import unittest as u
from unittest.mock import ANY, Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

SHOW = {'id': 7, 'name': 'North Pier', 'premiered': '2020-02-01',
        'externals': {'imdb': 'tt0000123'}}

class Catalog(u.TestCase):
    def test_identity(self):
        from ser_cli import catalog as c
        get = Mock(return_value=[{'show': SHOW}, {'show': SHOW}])
        self.assertEqual(c.shows('A & B', get), [SHOW])
        self.assertTrue(get.call_args.args[0].endswith('?q=A+%26+B'))
        c.shows(None, get)
        self.assertTrue(get.call_args.args[0].endswith('/schedule?country=US'))
    def test_limit(self):
        from ser_cli import catalog as c
        with patch('ser_cli.catalog.urlopen') as op:
            op.return_value.__enter__.return_value.read.return_value = b'x' * 4000001
            with self.assertRaisesRegex(ValueError, 'too large'):
                c.fetch('https://example.invalid')
            op.return_value.__enter__.return_value.read.assert_called_once_with(4000001)

class Episodes(u.TestCase):
    def test_order(self):
        from ser_cli import catalog as c
        rows = [dict(season=s, number=e, airstamp=t, name='Pilot') for s,e,t in
                [(2,1,'2020-01-02T00:00:00Z'),(1,None,None),(1,2,'2020-01-01T00:00:00Z'),
                 (1,3,'2099-01-01T00:00:00Z'),(1,4,'bad')]]
        get = Mock(return_value=rows)
        self.assertEqual(c.episodes(7, get, 1700000000), [(1,2,'Pilot'),(2,1,'Pilot')])
        get.assert_called_once_with('https://api.tvmaze.com/shows/7/episodes')

class Match(u.TestCase):
    def test_release_and_file_conflicts(self):
        from ser_cli.sources.matching import match
        from ser_cli.playback.files import choose
        for tags in ('S01E02 to 03','S01E02.through.03','S01E02 and 03',
                     'S01E02 Episode 03','S01E02.Ep03','S01E02 Season 2',
                     'S01 Episode 03','S01E02.Sample1','S01E02.Samples',
                     'S01E02.1920x1080.1x03'):
            label = 'North Pier '+tags
            with self.subTest(release=label):
                self.assertIsNone(match(label,SHOW,1,2))
            with self.subTest(file=label), self.assertRaises(ValueError):
                choose([label+'.mkv'],1,2,'episode')

    def test_dimensions_and_codecs_are_not_episode_tags(self):
        from ser_cli.sources.matching import match
        from ser_cli.playback.files import choose
        for suffix in ('1920x1080','HDR10.x265','1080p.WEB-DL'):
            label = 'North Pier S01E02.'+suffix
            with self.subTest(release=label):
                self.assertEqual(match(label,SHOW,1,2),'episode')
            with self.subTest(file=label):
                self.assertEqual(choose([label+'.mkv'],1,2,'pack'),0)

    def test_exact(self):
        from ser_cli.sources.matching import match
        for label in ['North.Pier.S01E02.1080p','North Pier 2020 S1E2']:
            self.assertEqual(match(label, SHOW, 1, 2), 'episode')
        self.assertEqual(match('North.Pier.S01.COMPLETE', SHOW, 1, 2), 'pack')
        for label in ['North.Pier.S01E020','North.Pier.S02E02','North.Pier.UK.S01E02',
                      'North.Pier.2018.S01E02','North.Pier.S01E02E03','North.Pier.S01E02-03',
                      'North.Pier.S01E02.sample','North.Pier.S01.E03']:
            self.assertIsNone(match(label, SHOW, 1, 2), label)

    def test_range_before_underscore(self):
        from ser_cli.sources.matching import match
        self.assertIsNone(match('North.Pier.S01E02-03_1080p', SHOW, 1, 2))
        self.assertEqual(match('North.Pier.S01E02_1080p', SHOW, 1, 2), 'episode')

    def test_conflicts(self):
        from ser_cli.sources.matching import match
        for tags in ['S01E02.S02E03','S01-S02','S01E02.S02','S01.S01E03',
                     'S01E02.1x03','S01E02.E03E04','S01-03','S01E02-03', 'S'+'9'*5000]:
            self.assertIsNone(match('North Pier '+tags, SHOW, 1, 2), tags)
        self.assertEqual(match('North Pier S01E02-1080p', SHOW, 1, 2), 'episode')

H = 'a' * 40
TITLE = 'North.Pier.S01E02.1080p'
EZ = dict(title=TITLE, hash=H.upper(), seeds='8', size_bytes='1000', season='1', episode='2')
BAY = dict(name=TITLE, info_hash=H, seeders='12', size='1000')

class Providers(u.TestCase):
    def test_eztv_short_page_without_matches(self):
        from ser_cli import sources as p
        page = {'torrents':[dict(EZ,episode='3')], 'torrents_count':101}
        with self.assertRaises(ValueError) as caught:
            p.eztv(SHOW,1,2,lambda _:page)
        self.assertNotIsInstance(caught.exception,p.PartialResults)

    def test_eztv_short_page_preserves_matches(self):
        from ser_cli import sources as p
        page = {'torrents':[EZ], 'torrents_count':101}
        with self.assertRaises(p.PartialResults) as caught:
            p.eztv(SHOW,1,2,lambda _:page)
        self.assertEqual([r.key for r in caught.exception.rows],[H])
        get = Mock(side_effect=[{'torrents':[EZ]*100, 'torrents_count':101},page])
        self.assertEqual(len(p.eztv(SHOW,1,2,get)),101)

    def test_projection(self):
        from ser_cli import sources as p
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
        from ser_cli import sources as p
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
        from ser_cli import sources as p
        get = Mock(return_value={'torrents':[dict(EZ,season='2'), dict(EZ,episode='20')]})
        self.assertEqual(p.eztv(SHOW,1,2,get), [])

    def test_eztv_counts(self):
        from ser_cli import sources as p
        for rows, count in [([],5), ([EZ],0), ([EZ],None), ([],False), ([EZ],-1), ([], 'bad')]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                p.eztv(SHOW,1,2,lambda _: {'torrents':rows,'torrents_count':count})
        self.assertEqual(p.eztv(SHOW,1,2,lambda _: {'torrents':[],'torrents_count':'0'}), [])

    def test_eztv_empty_later_page(self):
        from ser_cli import sources as p
        page = {'torrents':[EZ]*100}
        get = Mock(side_effect=[page, {'torrents':[], 'torrents_count':100}])
        self.assertEqual(len(p.eztv(SHOW,1,2,get)), 100)
        for first, second in [(page, {'torrents':[], 'torrents_count':101}),
                              (dict(page,torrents_count=101), {'torrents':[]})]:
            with self.assertRaises(p.PartialResults) as caught:
                p.eztv(SHOW,1,2,Mock(side_effect=[first,second]))
            self.assertEqual(len(caught.exception.rows), 100)

    def test_pages(self):
        from ser_cli import sources as p
        page = {'torrents':[EZ]*100}
        get = Mock(return_value=page)
        self.assertEqual(len(p.eztv(SHOW,1,2,get)), 300)
        self.assertEqual([c.args[0][-6:] for c in get.call_args_list], ['page=1','page=2','page=3'])
        for failure in [TimeoutError(), {'torrents':[None]}]:
            with self.assertRaises(p.PartialResults) as caught:
                p.eztv(SHOW,1,2,Mock(side_effect=[page,failure]))
            self.assertEqual(len(caught.exception.rows), 100)

class Ranking(u.TestCase):
    def test_quality_and_tie_breakers(self):
        from ser_cli.sources import Release, search
        def row(key,height=1080,seeds=8,size=1000,kind='episode'):
            return Release('A',TITLE,key*40,seeds,size,height,kind)
        expected = [row('c',seeds=9),row('a'),row('b'),row('d',size=2000),
                    row('e',kind='pack'),row('f',720,20),row('1',2160),
                    row('2',480),row('3',0),row('4',seeds=0)]
        self.assertEqual(search(SHOW,1,2,{'A':lambda *_:expected[::-1]}),(expected,[]))

    def test_partial(self):
        from ser_cli.sources import Release, search
        from dataclasses import replace
        a = Release('A',TITLE,H,8,1000,1080,'episode')
        b = replace(a,key='b'*40,seeds=0,height=2160)
        bad = Mock(side_effect=TimeoutError())
        providers = {'A':lambda *_:[b,a], 'B':lambda *_:[replace(a,seeds=12)], 'C':bad}
        rows, errors = search(SHOW,1,2,providers)
        self.assertEqual([r.seeds for r in rows],[12,0])
        self.assertEqual(errors,['C'])
        self.assertEqual(search(SHOW,1,2,{'C':bad}),([],['C']))
        self.assertEqual(search(SHOW,1,2,{'A':lambda *_:[]}),([],[]))

    def test_opt_in(self):
        from ser_cli import settings
        from ser_cli.sources import search
        with patch('ser_cli.sources.eztv',return_value=[]) as ez, patch('ser_cli.sources.bay',return_value=[]) as bay, \
             patch.dict('os.environ',SER_CLI_PROVIDERS=''), patch.object(settings,'current',settings.Settings()):
            with self.assertRaisesRegex(ValueError,'SER_CLI_PROVIDERS'):
                search(SHOW,1,2)
            self.assertEqual(search(SHOW,1,2,{}),([],[]))
            ez.assert_not_called()
            bay.assert_not_called()
            settings.current = settings.Settings(('bay',))
            self.assertEqual(search(SHOW,1,2),([],[]))
            ez.assert_not_called()
            bay.assert_called_once_with(SHOW,1,2)
            settings.current = settings.Settings(('eztv','bay'))
            search(SHOW,1,2)
            ez.assert_called_once_with(SHOW,1,2)
            self.assertEqual(bay.call_count,2)

    def test_iterable_outage(self):
        from ser_cli.sources import Release, search
        row = Release('A',TITLE,H,8,1000,1080,'episode')
        def pages(*args):
            yield row
            raise TimeoutError()
        self.assertEqual(search(SHOW,1,2,{'A':pages}), ([row],['A']))

    def test_later_outage(self):
        from ser_cli.sources import eztv, search
        get = Mock(side_effect=[{'torrents':[EZ]*100}, TimeoutError()])
        rows, errors = search(SHOW,1,2,{'EZTV':lambda *args:eztv(*args,get)})
        self.assertEqual([r.key for r in rows], [H])
        self.assertEqual(errors,['EZTV'])

class Files(u.TestCase):
    def test_numeric_fallback_must_agree(self):
        from ser_cli.playback.files import choose
        for path in ('03.mkv','dir/20.mp4','003.webm'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path],1,2,'episode')
        self.assertEqual(choose(['02.mkv'],1,2,'episode'),0)
        with self.assertRaises(ValueError):
            choose(['02.mkv'],1,2,'pack')

    def test_codec_after_numeric_label(self):
        from ser_cli.playback.files import choose
        for path in ('S01E02.HDR10.x265.mkv','S01E02.HDR10.x264.mkv',
                     'North.HDR10.x265/S01E02.mkv'):
            with self.subTest(path=path):
                self.assertEqual(choose([path],1,2,'pack'),0)
        for path in ('S01E02.North1x265.mkv','S01E02.North1 x03.HDR10.x265.mkv'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path],1,2,'pack')

    def test_embedded_alternate(self):
        from ser_cli.playback.files import choose
        for kind,path in [('episode','North1x03.mkv'),('pack','S01E02.North1x03.mkv'),
                          ('pack','North1x03/S01E02.mkv')]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path],1,2,kind)

    def test_pack(self):
        from ser_cli.playback.files import choose
        paths = ['dir/S01E01.mkv','dir/S01E02.sample.mp4','dir/S01E02.mkv','note.txt']
        self.assertEqual(choose(paths,1,2,'pack'),2)
        self.assertEqual(choose(['video.mp4'],1,2,'episode'),0)
        for group in [['S01E03.mkv'],['../S01E02.mkv'],['S01E02.mkv','S01E02.mp4'],
                      ['S01E02E03.mkv'], ['S01E02-03.mkv'], ['S01E02.mkv.exe']]:
            with self.assertRaises(ValueError):
                choose(group,1,2,'episode')
        with self.assertRaises(ValueError):
            choose(['video.mp4'],1,2,'pack')

    def test_conflicting_or_sample(self):
        from ser_cli.playback.files import choose
        for stem in ('S01E02.E03','S01E02.S02','S01E02 1x03','S01E02 + 03',
                     'S01E02 – 03','S01E02 to 03','S01 E03','Season 2 Episode 3',
                     'S01E02.E 03','S01E02 03','S01E020','S01E02-03-04',
                     'S02/video','S02/S01E02','Samples/S01E02','sample_1/video',
                     'NorthS01E03','S01E02.NorthS02E03','S01E02 thru 03',
                     'S01E02-sample1','S01E02sample','S01E02.S01E03'):
            with self.subTest(stem=stem), self.assertRaises(ValueError):
                choose([stem+'.mkv'],1,2,'episode')
        self.assertEqual(choose(['North.S01/North_S01E02_1080p.mkv'],1,2,'pack'),0)

class Pieces(u.TestCase):
    def test_boundary(self):
        from ser_cli.playback.swarm import chunks, piece
        from threading import Event
        read = Mock(side_effect=[b'xxAB',b'CDEF',b'Gzzz'])
        self.assertEqual(b''.join(chunks(2,4,1,6,read)), b'BCDEFG')
        self.assertEqual([c.args[0] for c in read.call_args_list],[0,1,2])
        handle = Mock()
        handle.status.return_value = Mock(num_peers=2,download_payload_rate=4096)
        with self.assertRaisesRegex(TimeoutError,'Piece 0 stalled .*2 peers, 4 KiB/s'):
            piece(Mock(),handle,0,Event(),timeout=0)
        with self.assertRaises(OSError):
            list(chunks(2,4,0,1,lambda i:b'x'))

    def test_alert_and_cancel(self):
        from ser_cli.playback.swarm import piece, lt
        from threading import Event
        session, handle, stop = Mock(), Mock(), Event()
        data = bytearray(b'piece')
        alert = Mock(spec=lt.read_piece_alert,piece=3,buffer=data)
        alert.error.value.return_value = 0
        session.pop_alerts.return_value = [Mock(spec=lt.read_piece_alert,piece=1),alert]
        result = piece(session,handle,3,stop,1)
        data.clear()
        self.assertEqual(result,b'piece')
        handle.set_piece_deadline.assert_called_once_with(3,0,lt.torrent_handle.alert_when_available)
        alert.error.value.return_value = 1
        with self.assertRaises(OSError):
            piece(session,handle,3,stop,1)
        stop.set()
        with self.assertRaises(InterruptedError):
            piece(session,handle,3,stop,1)

class Lifetime(u.TestCase):
    def test_tcp_mode_keeps_dht_discovery(self):
        from ser_cli.playback import swarm as w
        from ser_cli import settings
        with TemporaryDirectory() as tmp, patch.dict('os.environ',clear=True):
            for value,enabled in [(None,False),('',False),('1',False),('0',True)]:
                env = {'XDG_CONFIG_HOME':tmp}
                if value is not None:
                    env['SER_CLI_TCP_ONLY'] = value
                with patch.object(settings,'current',settings.load(env)), patch.object(w.lt,'session') as create:
                    w.new_session()
                    flags = {**w.lt.default_settings(),**create.call_args.args[0]}
                    self.assertTrue(flags['enable_dht'])
                    for direction in ('incoming','outgoing'):
                        self.assertTrue(flags[f'enable_{direction}_tcp'])
                        self.assertEqual(flags[f'enable_{direction}_utp'],enabled)

    def test_cleanup(self):
        from ser_cli.playback import swarm as w
        from ser_cli.sources import Release
        r = Release('A',TITLE,H,8,1000,1080,'episode')
        session = Mock()
        h = session.add_torrent.return_value
        h.torrent_file.return_value = None
        with self.assertRaises(TimeoutError):
            with w.open_swarm(r,1,2,lambda:session,timeout=0):
                self.fail('no metadata')
        session.remove_torrent.assert_called_once_with(h)
        self.assertFalse(Path(session.add_torrent.call_args.args[0].save_path).exists())
        with self.assertRaises(ValueError):
            w.params(H+'&tr=bad','.')

    def fixture(self):
        from ser_cli.sources import Release
        session = Mock()
        h = session.add_torrent.return_value
        ti = h.torrent_file.return_value
        ti.priv.return_value = False
        ti.piece_length.return_value = 4
        fs = ti.layout.return_value
        fs.num_files.return_value = 2
        fs.file_flags.return_value = 0
        fs.file_path.side_effect = ['S01E01.mkv','S01E02.mkv']
        fs.file_size.return_value = 3
        fs.file_offset.return_value = 2
        return Release('A',TITLE,H,8,1000,1080,'pack'), session, h, ti

    def test_startup_stages(self):
        from ser_cli.playback import swarm as w
        r, session, h, ti = self.fixture()
        h.torrent_file.side_effect = [None,None,ti]
        h.status.return_value.list_peers = 1
        h.get_file_priorities.return_value = [0,4]
        with patch('ser_cli.playback.swarm.sleep'), patch('ser_cli.playback.swarm.diag.event') as log, \
             patch('ser_cli.playback.swarm.piece',return_value=b'xxAB'), \
             w.open_swarm(r,1,2,lambda:session) as (_,stream,_):
            self.assertEqual(b''.join(stream(0,1)),b'AB')
        events = {c.args[0]:c.kwargs for c in log.call_args_list}
        self.assertIn('swarm.peer',events)
        self.assertIn('retrieval_ms',events['swarm.metadata'])
        self.assertIn('buffer_ms',events['swarm.first_piece'])

    def test_cold_start_retries_after_bootstrap(self):
        from ser_cli.playback import swarm as w
        r, session, h, ti = self.fixture()
        h.get_file_priorities.return_value = [0,4]
        h.status.return_value.num_peers = 0
        clock = [0.0]
        lookups = []
        h.force_dht_announce.side_effect = lambda: lookups.append(clock[0])
        h.torrent_file.side_effect = lambda: ti if lookups else None
        with patch('ser_cli.playback.swarm.monotonic',lambda:clock[0]), \
             patch('ser_cli.playback.swarm.sleep',lambda delay:clock.__setitem__(0,clock[0]+delay)):
            with w.open_swarm(r,1,2,lambda:session,timeout=10) as media:
                self.assertEqual(media[0],3)
        self.assertEqual(len(lookups),1)
        self.assertAlmostEqual(lookups[0],4,delta=0.2)

    def test_discovery_timeout_is_bounded_and_reports_peers(self):
        from ser_cli.playback import swarm as w
        for connected, retries in [(0,3),(2,0)]:
            with self.subTest(connected=connected):
                r, session, h, _ = self.fixture()
                h.torrent_file.return_value = None
                h.status.return_value.num_peers = connected
                h.status.return_value.list_peers = 8
                clock = [0.0]
                with patch('ser_cli.playback.swarm.monotonic',lambda:clock[0]), \
                     patch('ser_cli.playback.swarm.sleep',lambda delay:clock.__setitem__(0,clock[0]+delay)), \
                     self.assertRaisesRegex(TimeoutError,f'{connected} connected, 8 known'), \
                     w.open_swarm(r,1,2,lambda:session):
                    self.fail('metadata unavailable')
                self.assertEqual(h.force_dht_announce.call_count,retries)
                self.assertAlmostEqual(clock[0],60,delta=0.2)
                session.remove_torrent.assert_called_once_with(h)

    def test_unsafe_metadata(self):
        from ser_cli.playback import swarm as w
        for private in (False,True):
            r, session, h, ti = self.fixture()
            ti.priv.return_value = private
            if not private:
                ti.layout.return_value.file_flags.side_effect = [w.lt.file_storage.flag_symlink,0]
            with self.assertRaises(ValueError), w.open_swarm(r,1,2,lambda:session,timeout=0):
                self.fail('unsafe metadata')
            h.prioritize_files.assert_not_called()
            session.remove_torrent.assert_called_once_with(h)

    def test_ready_and_stalled(self):
        from ser_cli.playback import swarm as w
        r, session, h, ti = self.fixture()
        h.get_file_priorities.side_effect = [[0,0],[0,4]]
        with w.open_swarm(r,1,2,lambda:session,timeout=1) as (size,stream,stop):
            self.assertEqual(h.get_file_priorities.call_count,2)
            h.prioritize_files.assert_called_once_with([0,4])
            self.assertEqual(size,3)
            with patch('ser_cli.playback.swarm.piece',side_effect=[b'xxAB',b'Czzz']):
                self.assertEqual(b''.join(stream(0,2)),b'ABC')
            with self.assertRaises(ValueError):
                list(stream(0,3))
        self.assertTrue(stop.is_set())
        session.remove_torrent.assert_called_once_with(h)
        r, session, h, ti = self.fixture()
        h.get_file_priorities.return_value = [0,0]
        with self.assertRaises(TimeoutError), w.open_swarm(r,1,2,lambda:session,timeout=0):
            self.fail('priority not ready')
        session.remove_torrent.assert_called_once_with(h)

    def test_offline_binding(self):
        from ser_cli.playback import swarm as w
        from ser_cli.sources import Release
        from hashlib import sha1
        from functools import partial
        lt = w.lt
        info = {b'name':b'test',b'piece length':16384,b'pieces':sha1(b'abcdef').digest(),
                b'files':[{b'path':[b'S01E01.mkv'],b'length':2},{b'path':[b'S01E02.mkv'],b'length':4}]}
        r = Release('A',TITLE,sha1(lt.bencode(info)).hexdigest(),8,6,1080,'pack')
        session = lt.session(dict(enable_dht=False,enable_lsd=False,enable_natpmp=False,
                                  enable_upnp=False,listen_interfaces='127.0.0.1:0'))
        def add(p):
            self.assertFalse(p.trackers)
            self.assertTrue(p.flags & lt.torrent_flags.default_dont_download)
            handle = session.add_torrent(p)
            handle.set_metadata(lt.bencode(info))
            return handle
        adapter = Mock(wraps=session)
        adapter.add_torrent.side_effect = add
        with w.open_swarm(r,1,2,lambda:adapter,timeout=3) as (size,stream,stop):
            h, = session.get_torrents()
            self.assertEqual(h.get_file_priorities(),[0,4])
            h.add_piece(0,b'abcdef',0)
            with patch('ser_cli.playback.swarm.piece',side_effect=partial(w.piece,timeout=3)):
                self.assertEqual(b''.join(stream(1,size-1)),b'def')
        self.assertFalse(session.get_torrents())

class Ranges(u.TestCase):
    def test_bounds(self):
        from ser_cli.playback.bridge import bounds
        for request,expected in [(None,(0,9)),('bytes=2-4',(2,4)),('bytes=8-',(8,9)),
                                 ('bytes=-3',(7,9)),('bytes=2-99',(2,9))]:
            self.assertEqual(bounds(request,10),expected)
        for request in ('bytes=10-','bytes=3-2','bytes=-0','bytes=1-2,4-5','x'):
            with self.assertRaises(ValueError):
                bounds(request,10)

class HTTP(u.TestCase):
    def test_write_timeout_allows_retry(self):
        from ser_cli.playback.bridge import serve
        from socket import socket
        from threading import Event
        from http.client import IncompleteRead
        from urllib.request import build_opener, ProxyHandler
        get = build_opener(ProxyHandler({})).open
        stop = Event()
        send = socket.sendall
        def stalled(sock,data,*args):
            if data == b'abc':
                raise TimeoutError('client paused')
            return send(sock,data,*args)
        with serve(3,lambda a,b:[b'abc'],stop) as url:
            with patch.object(socket,'sendall',stalled), get(url,timeout=2) as response:
                with self.assertRaises(IncompleteRead):
                    response.read()
            self.assertFalse(stop.is_set())
            with get(url,timeout=2) as response:
                self.assertEqual(response.read(),b'abc')

    def test_cancel_partial_headers(self):
        from ser_cli.playback.bridge import serve
        from http.server import BaseHTTPRequestHandler
        from socket import create_connection
        from threading import Event, Timer
        from urllib.parse import urlsplit
        from time import monotonic
        started = Event()
        parse = BaseHTTPRequestHandler.parse_request
        def parsing(handler):
            started.set()
            return parse(handler)
        with patch.object(BaseHTTPRequestHandler,'parse_request',parsing):
            with serve(3,lambda a,b:[b'abc'],Event()) as url:
                parts = urlsplit(url)
                client = create_connection((parts.hostname,parts.port),timeout=2)
                self.addCleanup(client.close)
                client.sendall(f'GET {parts.path} HTTP/1.0\r\nX-Partial: '.encode())
                self.assertTrue(started.wait(1))
                guard = Timer(2,client.close)
                guard.start()
                self.addCleanup(guard.cancel)
                start = monotonic()
            self.assertLess(monotonic()-start,1)

    def test_local(self):
        from ser_cli.playback.bridge import serve
        from urllib.request import Request,build_opener,ProxyHandler
        from urllib.error import HTTPError
        from threading import Event
        get = build_opener(ProxyHandler({})).open
        stop = Event()
        with serve(6,lambda a,b:[b'abcdef'[a:b+1]],stop) as url:
            with get(Request(url,method='HEAD'),timeout=2) as r:
                self.assertEqual(r.headers['Content-Length'],'6')
            with get(Request(url,headers={'Range':'bytes=1-3'}),timeout=2) as r:
                self.assertEqual((r.status,r.read(),r.headers['Content-Range']),(206,b'bcd','bytes 1-3/6'))
            for req,code in [(Request(url,headers={'Range':'bytes=6-'}),416),(url+'wrong',404)]:
                with self.assertRaises(HTTPError) as err:
                    get(req,timeout=2)
                self.assertEqual(err.exception.code,code)
                err.exception.close()
        self.assertTrue(stop.is_set())
        with self.assertRaises(OSError):
            get(url,timeout=2)

    def test_failure(self):
        from ser_cli.playback.bridge import serve
        from urllib.request import build_opener,ProxyHandler
        from http.client import IncompleteRead
        from threading import Event
        get = build_opener(ProxyHandler({})).open
        for failure in (TimeoutError('stalled'),ValueError('bad data'),BrokenPipeError('source')):
            stop = Event()
            with self.subTest(failure=failure), self.assertRaises(type(failure)) as err:
                with serve(6,Mock(side_effect=failure),stop) as url:
                    with get(url,timeout=2) as r, self.assertRaises(IncompleteRead):
                        r.read()
                    self.assertTrue(stop.is_set())
            self.assertIs(err.exception,failure)
        with self.assertRaisesRegex(OSError,'short'):
            with serve(6,lambda a,b:[b'ab'],Event()) as url:
                with get(url,timeout=2) as r, self.assertRaises(IncompleteRead):
                    r.read()

    def test_cancel_during_read(self):
        from ser_cli.playback.bridge import serve
        from urllib.request import build_opener,ProxyHandler
        from threading import Event
        stop, started = Event(), Event()
        def waiting(a,b):
            started.set()
            if not stop.wait(2):
                raise RuntimeError('cancel not received')
            raise InterruptedError('playback stopped')
        with serve(6,waiting,stop) as url:
            with build_opener(ProxyHandler({})).open(url,timeout=2):
                self.assertTrue(started.wait(1))
        self.assertTrue(stop.is_set())


class History(u.TestCase):
    def test_resume(self):
        from ser_cli.history import history,record,recent,position
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'state.db'
            db = history(path)
            record(db,SHOW,1,2,42,False)
            db.close()
            db = history(path)
            self.assertEqual(recent(db),[(SHOW,1,2,42)])
            self.assertEqual(position(db,7,1,2),42)
            self.assertEqual(position(db,7,2,2),0)
            record(db,SHOW,1,2,55,True)
            self.assertEqual(recent(db),[])
            self.assertEqual(position(db,7,1,2),0)
            db.close()


class MpvTest(u.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict('os.environ',MPV_HOME=str(self.profile)))

    def quit_after(self,seconds):
        script = self.profile/'timer.lua'
        script.write_text(f"mp.add_timeout({seconds}, function() mp.commandv('quit') end)")
        return f'--script={script}'


class Player(MpvTest):
    def test_excessive_mpv_output_keeps_only_pipe_tail(self):
        import os
        import sys
        from ser_cli.playback.mpv import player
        with TemporaryDirectory() as tmp:
            mpv = Path(tmp)/'mpv'
            mpv.write_text(f'#!{sys.executable}\n' + r'''
import os
import stat
import sys
if not stat.S_ISFIFO(os.fstat(1).st_mode):
    sys.exit('expected a pipe')
sys.stdout.buffer.write(b'x' * (2**20))
sys.stdout.flush()
sys.stderr.buffer.write(b'final'.ljust(4096))
sys.exit(7)
''')
            mpv.chmod(0o700)
            with patch.dict(os.environ,PATH=tmp), self.assertRaises(RuntimeError) as error:
                player('http://localhost/stream',0)
            self.assertEqual(str(error.exception),'mpv exit 7: final')

    def test_stream_error_survives_mpv_exit(self):
        from ser_cli.playback.bridge import serve
        from threading import Event
        from ser_cli.playback.mpv import player
        def stalled(a,b):
            raise TimeoutError('piece stalled')
        with self.assertRaisesRegex(TimeoutError,'piece stalled'), serve(512,stalled,Event()) as url:
            player(url,0,['--ao=null','--vo=null'])

    def test_player_error_detail_without_url(self):
        from ser_cli.playback.bridge import serve
        from threading import Event
        from ser_cli.playback.mpv import player
        with serve(512,lambda a,b:[bytes(b-a+1)],Event()) as url:
            with self.assertRaisesRegex(RuntimeError,'mpv.*exit .*format') as error:
                player(url,0,['--ao=null','--vo=null'])
            self.assertNotIn(url,str(error.exception))
            self.assertNotIn('try another release',str(error.exception))

    def test_events(self):
        from ser_cli.playback.mpv import player
        import wave
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'clip.wav'
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','none'))
                f.writeframes(bytes(32000))
            flags = ['--ao=null','--vo=null']
            from ser_cli import settings
            (self.profile/'mpv.conf').write_text('volume=37\nkeep-open=yes\nidle=yes\nloop-file=inf\n')
            (self.profile/'input.conf').write_text('F9 show-text ser-test\n')
            scripts = self.profile/'scripts'
            scripts.mkdir()
            marker = self.profile/'loaded'
            (scripts/'probe.lua').write_text('''
mp.register_event('file-loaded', function()
    for _, binding in ipairs(mp.get_property_native('input-bindings')) do
        if binding.key == 'F9' and binding.cmd == 'show-text ser-test' then
            local f = assert(io.open(os.getenv('MPV_HOME') .. '/loaded', 'w'))
            f:write(mp.get_property_number('volume'))
            f:close()
        end
    end
end)
''')
            probe = Path(tmp)/'title.lua'
            probe.write_text(r'''
mp.register_event('file-loaded', function()
    local f = assert(io.open(os.getenv('MPV_HOME') .. '/title', 'w'))
    f:write(mp.get_property('media-title'), '\n', mp.command_native({'expand-text', mp.get_property('options/title')}))
    f:close()
end)
''')
            for clean in (True,False):
                with self.subTest(clean=clean), patch.object(settings,'current',settings.Settings(mpv_clean=clean)):
                    title = f'North Pier — S01E02 — Café & ${{filename}} {clean}'
                    self.assertTrue(player(str(path),0,flags+[f'--script={probe}'],title=title)[1])
                    self.assertEqual((self.profile/'title').read_text().splitlines(),[title,title])
                    if clean:
                        self.assertFalse(marker.exists())
                    else:
                        self.assertEqual(float(marker.read_text()),37)
                    pos,done = player(str(path),1,flags+[self.quit_after(0.6)])
                    self.assertFalse(done)
                    self.assertGreaterEqual(pos,1)
                    with self.assertRaises(RuntimeError):
                        player(str(path)+'missing',0,flags)

    def test_no_playlist_requests(self):
        from ser_cli.playback.bridge import serve
        from threading import Event
        from ser_cli.playback.mpv import player
        requests = []
        def target(a,b):
            requests.append((a,b))
            yield bytes(b-a+1)
        with serve(512,target,Event()) as other:
            data = f'#EXTM3U\n{other}\n'.encode()
            with serve(len(data),lambda a,b:[data[a:b+1]],Event()) as url:
                from ser_cli import settings
                for clean in (False,True):
                    with patch.object(settings,'current',settings.Settings(mpv_clean=clean)), self.assertRaises(RuntimeError):
                        player(url,0,['--ao=null','--vo=null'])
        self.assertEqual(requests,[])


class Pipeline(u.TestCase):
    def test_playback_title(self):
        from ser_cli.playback.mpv import playback_title
        for name in (None,'','  ','Untitled'):
            self.assertEqual(playback_title(SHOW,2,6,name),'North Pier — S02E06')
        self.assertEqual(playback_title(SHOW,2,6,' Café & ${filename} '),
                         'North Pier — S02E06 — Café & ${filename}')


    def test_retry(self):
        from ser_cli import playback, history
        from contextlib import nullcontext
        with TemporaryDirectory() as tmp:
            db = history.history(Path(tmp)/'test.db')
            history.record(db,SHOW,1,2,32,False)
            with patch('ser_cli.playback.open_swarm',side_effect=lambda *_:nullcontext((1,None,None))), \
                 patch('ser_cli.playback.serve',side_effect=lambda *_:nullcontext('http://127.0.0.1:1234/new')), \
                 patch('ser_cli.playback.player',side_effect=[RuntimeError('bad'),(60,False),(80,True)]) as run:
                with self.assertRaises(RuntimeError):
                    playback.play(db,SHOW,1,2,Mock())
                self.assertEqual(history.position(db,7,1,2),32)
                self.assertFalse(playback.play(db,SHOW,1,2,Mock()))
                run.assert_called_with('http://127.0.0.1:1234/new',32,title='North Pier — S01E02',selected=ANY)
                self.assertTrue(playback.play(db,SHOW,1,2,Mock()))
                run.assert_called_with('http://127.0.0.1:1234/new',60,title='North Pier — S01E02',selected=ANY)
                self.assertEqual(history.recent(db),[])
            db.close()

    def test_late_failure_and_early_quit(self):
        from ser_cli import playback, history
        from contextlib import closing,contextmanager,nullcontext
        @contextmanager
        def broken():
            yield 'local'
            raise TimeoutError('buffering failed')
        with TemporaryDirectory() as tmp, closing(history.history(Path(tmp)/'test.db')) as db:
            history.record(db,SHOW,1,2,32,False)
            with patch('ser_cli.playback.open_swarm',side_effect=lambda *_:nullcontext((1,None,None))), \
                 patch('ser_cli.playback.serve',side_effect=[broken(),nullcontext('retry')]), \
                 patch('ser_cli.playback.player',side_effect=[(80,True),(0,False)]):
                with self.assertRaises(TimeoutError):
                    playback.play(db,SHOW,1,2,Mock())
                self.assertEqual(history.position(db,7,1,2),32)
                self.assertFalse(playback.play(db,SHOW,1,2,Mock()))
                self.assertEqual(history.position(db,7,1,2),32)


class Engine(MpvTest):
    def test_local_playback(self):
        import libtorrent as lt
        import subprocess
        from ser_cli.playback import swarm
        from ser_cli.playback import bridge
        from ser_cli import playback, history
        from threading import Event
        from time import monotonic,sleep
        with TemporaryDirectory() as folder:
            path = Path(folder)/'North.Pier.S01E02.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=size=320x180:rate=24',
                            '-t','2','-c:v','mpeg4',str(path)],check=True)
            builder = lt.create_torrent(lt.list_files(str(path)))
            lt.set_piece_hashes(builder,folder)
            p = lt.add_torrent_params()
            p.ti = lt.torrent_info(builder.generate())
            p.save_path = folder
            session = local_session()
            h = session.add_torrent(p)
            try:
                end = monotonic()+10
                while not h.status().is_seeding and monotonic()<end:
                    sleep(0.05)
                self.assertTrue(h.status().is_seeding)
                stop = Event()
                def stream(a,b):
                    return swarm.chunks(0,p.ti.piece_length(),a,b,
                                        lambda i:swarm.piece(session,h,i,stop,5))
                with bridge.serve(path.stat().st_size,stream,stop) as url:
                    self.assertTrue(playback.player(url,0,['--vo=null','--ao=null'])[1])
            finally:
                session.remove_torrent(h)
                del h,session

    def test_real_quit_and_resume(self):
        from ser_cli import playback, history
        import wave
        from contextlib import closing, nullcontext
        from threading import Event
        with TemporaryDirectory() as folder:
            path = Path(folder)/'clip.wav'
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','none'))
                f.writeframes(bytes(80000))
            data = path.read_bytes()
            def media(*_):
                return nullcontext((len(data),lambda a,b:[data[a:b+1]],Event()))
            real = playback.player
            calls = []
            def headless(url,start,*,title,selected):
                calls.append((url,start))
                return real(url,start,['--vo=null','--ao=null',self.quit_after(1.6)],title=title)
            state = Path(folder)/'state.db'
            with patch('ser_cli.playback.open_swarm',side_effect=media), patch('ser_cli.playback.player',side_effect=headless):
                with closing(history.history(state)) as db:
                    self.assertFalse(playback.play(db,SHOW,1,2,Mock()))
                with closing(history.history(state)) as db:
                    saved = history.position(db,7,1,2)
                    self.assertGreater(saved,0)
                    self.assertFalse(playback.play(db,SHOW,1,2,Mock()))
                    self.assertNotEqual(calls[0][0],calls[1][0])
                    self.assertEqual(calls[1][1],saved)
                    self.assertGreater(history.position(db,7,1,2),saved)


def local_session():
    import libtorrent as lt
    return lt.session({'listen_interfaces':'127.0.0.1:0','enable_dht':False,
                       'enable_lsd':False,'enable_upnp':False,'enable_natpmp':False})

class Menu(u.TestCase):
    def test_fullscreen_cleanup(self):
        from ser_cli import ui
        from io import StringIO
        for error in (None,KeyboardInterrupt,EOFError,RuntimeError,AssertionError):
            with self.subTest(error=error), patch('ser_cli.terminal.interactive',return_value=True), \
                 patch('sys.stdout',new_callable=StringIO) as out:
                def session():
                    with terminal.fullscreen():
                        print('inside')
                        if error:
                            raise error()
                if error:
                    self.assertRaises(error,session)
                else:
                    session()
                self.assertEqual(out.getvalue(),
                    '\033[?1049h\033[2J\033[Hser-cli\ninside\n\033[0m\033[?25h\033[?1049l')

    def test_redirected_output(self):
        from ser_cli import ui
        from io import StringIO
        with patch('sys.stdin.isatty',return_value=True), \
             patch('sys.stdout',new_callable=StringIO) as out, terminal.fullscreen():
            terminal.redraw()
            self.assertEqual(out.getvalue(),'')

    def test_identity(self):
        from ser_cli import ui
        with patch('ser_cli.terminal.subprocess.run') as run:
            run.return_value = Mock(returncode=0,stdout='1\tSame\n')
            self.assertEqual(ui.pick('Title',[7,8],lambda x:'Same\n\x1b[2J'),8)
            self.assertIn('--height=-1',run.call_args.args[0])
            data = run.call_args.kwargs['input']
            self.assertNotIn('\x1b',data)
            self.assertEqual(ui.pick("Title",[7,8],initial=1),8)
            self.assertIn("--bind=load:pos(2)",run.call_args.args[0])
            self.assertEqual(len(data.splitlines()),2)
            run.return_value = Mock(returncode=130,stdout='')
            self.assertIsNone(ui.pick('Back',[1]))
            self.assertIsNone(ui.pick('Empty',[]))
            self.assertEqual(run.call_count,3)

    def test_quit_even_without_matches(self):
        from ser_cli import ui
        with patch('ser_cli.terminal.subprocess.run') as run:
            for code,row in [(0,'0\tx\n'),(1,'')]:
                run.return_value = Mock(returncode=code,stdout='__QUIT__\n'+row)
                with self.assertRaises(KeyboardInterrupt):
                    ui.pick('Title\x1b',[1])
            self.assertIn('--bind=ctrl-c:print(__QUIT__)+accept',run.call_args.args[0])
            self.assertNotIn('\x1b',''.join(run.call_args.args[0]))
            for key in ('FZF_DEFAULT_OPTS','FZF_DEFAULT_OPTS_FILE'):
                self.assertEqual(run.call_args.kwargs['env'][key],'')

    def test_pack_before_long_title(self):
        from ser_cli import ui
        r = Mock(height=1080,seeds=38,size=2**30,source='Bay',kind='pack',title='North'*100)
        self.assertIn('1080p   38 seeds    1.0 GiB  Bay   [pack] North',ui.clean(ui.release_label(r)))

class Next(u.TestCase):
    def setUp(self):
        from ser_cli import playback, history
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = history.history(Path(tmp.name)/'test.db')
        self.addCleanup(self.db.close)


    def test_cross_season(self):
        from ser_cli import ui
        from ser_cli import playback, history
        episodes = [(1,2,'Finale'),(2,1,'Return')]
        r = Mock()
        with patch('ser_cli.ui.sources.search',return_value=([r],[])) as search, \
             patch('ser_cli.ui.pick',side_effect=[r,'Next S02E01',r]), \
             patch('ser_cli.ui.playback.play',side_effect=[True,False]) as play:
            ui.screen(self.db,SHOW,episodes,0)
            self.assertEqual(history.last_selection(self.db,SHOW["id"]),(2,1))
            self.assertEqual([c.args[1:] for c in search.call_args_list],[(1,2),(2,1)])
            self.assertEqual([c.kwargs['episode'] for c in play.call_args_list],['Finale','Return'])
    def test_cancel_and_end(self):
        from ser_cli import ui
        with patch('ser_cli.ui.sources.search',return_value=([Mock()],[])), \
             patch('ser_cli.ui.pick',side_effect=[None,Mock()]) as pick,patch('ser_cli.ui.playback.play',return_value=True) as play:
            ui.screen(self.db,SHOW,[(1,2,'End')],0)
            play.assert_not_called()
            ui.screen(self.db,SHOW,[(1,2,'End')],0)
            self.assertEqual(pick.call_count,2)

    def test_retry_by_choice_with_partial_outage(self):
        from ser_cli import ui
        rows = [Mock(),Mock()]
        with patch('ser_cli.ui.sources.search',return_value=(rows,['Bay'])), \
             patch('ser_cli.ui.pick',side_effect=rows) as pick, patch('builtins.input') as notice, \
             patch('ser_cli.ui.playback.play',side_effect=[RuntimeError('timeout'),False]) as play:
            ui.screen(self.db,dict(SHOW,name='X'*400),[(1,2,'First'),(2,1,'Second')],0)
            self.assertIn('timeout · try another release',notice.call_args.args[0])
            self.assertEqual([c.args[-1] for c in play.call_args_list],rows)
            self.assertEqual(pick.call_count,2)
            for c in pick.call_args_list:
                header = ui.clean(c.args[0])
                self.assertTrue(header.startswith('P2P shares your IP and uploads'))
                self.assertIn('unavailable: Bay',header)

    def test_provider_notices(self):
        from ser_cli import ui
        with patch('ser_cli.ui.sources.search',side_effect=[ValueError('disabled'),([],['Bay']),([],[])]), \
             patch('builtins.input') as notice,patch('ser_cli.ui.pick') as pick:
            for expected in ('disabled','No verified matches · unavailable: Bay','No verified matches'):
                ui.screen(self.db,SHOW,[(1,2,'First')],0)
                self.assertEqual(notice.call_args.args[0],expected+' · Enter to go back ')
            pick.assert_not_called()

class Navigation(u.TestCase):
    def test_saved_selection(self):
        from ser_cli import ui
        from ser_cli import playback, history
        from contextlib import closing
        eps = [(1,1,'Pilot'),(3,2,'Two'),(3,7,'Seven')]
        key = SHOW['id']
        with TemporaryDirectory() as tmp, patch('ser_cli.ui.catalog.episodes',return_value=eps), \
             patch('ser_cli.ui.sources.search',return_value=([],[])), patch('ser_cli.ui.notice'):
            path = Path(tmp)/'test.db'
            with closing(history.history(path)) as db:
                history.save_selection(db,key+1,1,1)
                with patch('ser_cli.ui.pick',side_effect=[3,2,None,None]) as pick:
                    ui.browse(db,SHOW)
                    self.assertEqual([c.kwargs['initial'] for c in pick.call_args_list],[0,0,1,1])
                self.assertEqual(history.season_progress(db,key,3),{})
                self.assertEqual(history.recent(db),[])
            with closing(history.history(path)) as db:
                with patch('ser_cli.ui.pick',side_effect=[3,None,None]) as pick:
                    ui.browse(db,SHOW)
                    self.assertEqual([c.kwargs['initial'] for c in pick.call_args_list],[1,1,1])
                self.assertEqual(history.last_selection(db,key),(3,7))
                self.assertEqual(history.last_selection(db,key+1),(1,1))
                eps.pop()
                with patch('ser_cli.ui.pick',side_effect=[3,None,None]) as pick:
                    ui.browse(db,SHOW)
                    self.assertEqual(pick.call_args_list[1].kwargs['initial'],0)
                history.record(db,SHOW,1,1,42,False)
                ui.browse(db,SHOW,(1,1))
                self.assertEqual(history.last_selection(db,key),(1,1))
                self.assertEqual(history.position(db,key,1,1),42)

    def test_episode_markers_refresh_after_playback(self):
        from ser_cli import ui
        from ser_cli import playback, history
        from contextlib import closing
        eps = [(2,6,'Six'),(2,7,'Seven'),(2,8,'Eight')]
        menus = []
        choices = iter([2,1,None,None])
        def pick(title,rows,label,*,initial):
            if rows == [0,1,2]:
                self.assertIn('* watched · ~ in progress',title)
                menus.append(list(map(label,rows)))
            return next(choices)

        with TemporaryDirectory() as tmp, closing(history.history(Path(tmp)/'test.db')) as db, \
             patch('ser_cli.ui.catalog.episodes',return_value=eps),patch('ser_cli.ui.pick',pick), \
             patch('ser_cli.ui.screen',side_effect=lambda *_: history.record(db,SHOW,2,7,100,True)):
            history.record(db,SHOW,2,6,0,True)
            history.record(db,SHOW,2,7,42,False)
            history.record(db,SHOW,1,8,100,True)
            history.record(db,dict(SHOW,id=8),2,8,100,True)
            ui.browse(db,SHOW)
        self.assertEqual(menus[0],['* S02E06  Six','~ S02E07  Seven','  S02E08  Eight'])
        self.assertEqual(menus[1][1],'* S02E07  Seven')

    @patch('ser_cli.ui.history.season_progress',return_value={})
    @patch("ser_cli.ui.history.last_selection",return_value=None)
    def test_levels(self,selection,progress):
        from ser_cli import ui
        eps = [(1,2,'First'),(2,1,'Second')]
        with patch('ser_cli.ui.catalog.episodes',return_value=eps),patch('ser_cli.ui.screen') as screen, \
             patch('ser_cli.ui.pick',side_effect=[2,1,None,None]) as pick:
            ui.browse(None,SHOW)
            screen.assert_called_once_with(None,SHOW,eps,1)
            ui.browse(None,SHOW,(1,2))
            screen.assert_called_with(None,SHOW,eps,0)
            self.assertEqual(pick.call_count,4)
            self.assertEqual([c.args[1] for c in pick.call_args_list],[[1,2],[1],[1],[1,2]])

    def test_missing_episodes(self):
        from ser_cli import ui
        with patch('ser_cli.ui.catalog.episodes',side_effect=[[],[(1,1,'Pilot')]]), \
             patch('ser_cli.ui.notice') as notice,patch('ser_cli.ui.screen') as screen:
            ui.browse(None,SHOW)
            notice.assert_called_once_with('No released numbered episodes')
            ui.browse(None,SHOW,(1,2))
            notice.assert_called_with('Episode no longer listed')
            screen.assert_not_called()

class Entry(u.TestCase):
    def test_query(self):
        from ser_cli import ui
        with patch('ser_cli.ui.catalog.shows',return_value=[SHOW]) as shows, \
             patch('ser_cli.ui.pick',side_effect=[SHOW,None,None]),patch('ser_cli.ui.browse') as browse:
            ui.home(None,'North Pier')
            shows.assert_called_once_with('North Pier')
            browse.assert_called_once_with(None,SHOW)
    def test_help(self):
        import subprocess
        result = subprocess.run(['./ser-cli','--help'],capture_output=True,text=True)
        self.assertEqual(result.returncode,0)
        self.assertIn('P2P',result.stdout)

    def test_home_choices(self):
        from ser_cli import ui
        row = (SHOW,1,2,42)
        choices = ['Search','Continue watching','Airing today']
        with patch('ser_cli.ui.pick',side_effect=['Search','Continue watching',row,'Airing today',None,None]) as pick, \
             patch('builtins.input',return_value='  '),patch('ser_cli.ui.history.recent',return_value=[row]), \
             patch('ser_cli.ui.catalog.shows',return_value=[SHOW]) as shows,patch('ser_cli.ui.browse') as browse:
            ui.home(None)
            self.assertEqual(pick.call_args_list[0].args[1],choices)
            browse.assert_called_once_with(None,SHOW,(1,2))
            shows.assert_called_once_with(None)

    def test_menu_exit_codes(self):
        from ser_cli import ui
        with TemporaryDirectory() as tmp, patch.dict('os.environ', XDG_STATE_HOME=tmp), patch('sys.argv',['ser-cli']),patch('ser_cli.ui.history.history') as history, \
             patch('ser_cli.terminal.subprocess.run') as run:
            for code,stdout,status in [(130,'',0),(0,'__QUIT__\n0\tx\n',130),(1,'__QUIT__\n',130)]:
                run.return_value = Mock(returncode=code,stdout=stdout)
                self.assertEqual(cli.main(),status)
            self.assertEqual(history.return_value.close.call_count,3)


class Diagnostics(u.TestCase):
    def setUp(self):
        from ser_cli import diagnostics as diag
        self.d = diag
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict('os.environ', XDG_STATE_HOME=str(self.tmp)))
        self.addCleanup(diag.finish)

    def test_rotation(self):
        d = self.d
        d.start()
        root = self.tmp/'ser-cli'
        self.assertEqual(root.stat().st_mode & 0o777,0o700)
        active = Path(d.hint().split('Log: ')[1])
        self.assertEqual(active.stat().st_mode & 0o777,0o600)
        unrelated = root/'ser-cli-notes.log'
        unrelated.touch()
        other = d.SessionLog()
        self.addCleanup(other.finish)
        with patch.object(d,'LIMIT',100), patch.object(d,'KEEP',2):
            other.rotate()
            for i in range(12):
                other.handle(d.logging.makeLogRecord({'msg':'x'*60}))
            other.finish()
            d.prune(root)
            self.assertTrue(active.exists())
            self.assertTrue(unrelated.exists())
            self.assertEqual(len(list(root.glob('*.log'))),4)

    def test_unavailable_and_fallback(self):
        d = self.d
        with patch.dict('os.environ', XDG_STATE_HOME='', HOME=str(self.tmp)):
            self.assertEqual(d.state_dir(),self.tmp/'.local/state/ser-cli')
        (self.tmp/'ser-cli').touch()
        d.start()
        d.event('test')
        self.assertEqual(d.hint(),'')

    def test_events(self):
        from ser_cli import sources
        from ser_cli.playback import swarm
        from ser_cli import ui
        from ser_cli import playback, history
        from threading import Event
        d = self.d
        d.start()
        token = 'x_-Z'*8
        private = [token,'192.0.2.5:44','[2001:db8::123]:80','::ffff:192.0.2.5']
        message = 'http://localhost/'+token+' '+' '.join(private)
        error = ui.failure(RuntimeError(message))
        path = Path(error.split('Log: ')[1])
        sources.search(SHOW,1,2,{'Bay':Mock(side_effect=sources.PartialResults([]))})
        handle = Mock()
        handle.status.return_value = Mock(num_peers=3,download_payload_rate=2048)
        with self.assertRaises(TimeoutError):
            swarm.piece(Mock(),handle,5,Event(),timeout=0)
        with patch('ser_cli.playback.mpv.subprocess.Popen') as popen, self.assertRaises(RuntimeError) as caught:
            proc = popen.return_value.__enter__.return_value
            proc.stdout.read.side_effect = [message.encode(),b'']
            proc.returncode = proc.wait.return_value = 7
            playback.player('http://localhost/'+token,0)
        log = path.read_text()
        for value in private:
            self.assertNotIn(value,log+error+str(caught.exception))
        for text in ('provider.partial provider=Bay','swarm.stall','piece=5 peers=3','mpv.exit status=7'):
            self.assertIn(text,log)

    def test_startup(self):
        from ser_cli import ui
        with patch('sys.argv',['ser-cli']), patch('ser_cli.ui.home'), patch('ser_cli.settings.load'), patch.object(cli.settings,'current'):
            self.assertEqual(cli.main(),0)
        log = next(self.d.state_dir().glob('*.log')).read_text()
        self.assertIn('startup.ready history_ms=',log)
        self.assertIn('ui.shutdown status=0',log)
