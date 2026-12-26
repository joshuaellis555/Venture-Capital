"""Print sheets for every v7 card (auction_engine/tts_v7/printsheets.py, Dec 26)."""
from auction_engine.tts_v7 import build, images as im, printsheets as ps


def test_print_sheets_hold_every_card(tmp_path):
    p1, p2 = ps.main(['--out', str(tmp_path)])
    groups = build.final_rows(build.DEFAULT_CARDS)
    n_spaces = sum(n for _, n in groups['spaces'])
    total = (len(groups['tier1']) + len(groups['tier2']) + len(groups['tier3']) + len(groups['starting'])
             + n_spaces + build.EVENT_DECK)
    listing = (tmp_path / 'card list.txt').read_text(encoding='utf-8')
    assert f'{total} cards' in listing.splitlines()[0]
    assert 'Pit Brokers' in listing and 'Curator' in listing and 'Floor Exchange' not in listing
    assert listing.count('Back Room Deal') == 2 and "Assayer's Yard" in listing
    faces, duplex, _ = ps.pages(groups, 'letter')
    assert len(duplex) == 2 * len(faces)
    assert all(pg.size == (1700, 2200) for pg in faces)               # letter at 200 dpi: cards at true size
    assert ps.page_size('a4') == (1654, 2338)
    for p in (p1, p2):
        assert open(p, 'rb').read(5) == b'%PDF-'


def test_space_faces_show_their_recall():
    groups = build.final_rows(build.DEFAULT_CARDS)
    yard = next(r for r, _ in groups['spaces'] if r[2] == "Assayer's Yard")
    assert yard[11]                                                    # v7 (Dec 26): Yard F, Recall ★2
    no_recall = list(yard)
    no_recall[11] = None
    assert im.space_face(yard).tobytes() != im.space_face(no_recall).tobytes()


def test_cut_square_corners():
    face = ps.square_corners(im.business_face(build.final_rows(build.DEFAULT_CARDS)['tier1'][0]))
    assert face.getpixel((0, 0)) == face.getpixel((im.CARD_W // 2, 4))
