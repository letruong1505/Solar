from solardesign.vnwords import vnd_in_words
from solardesign.pricebook import build_quote, load_pricebook
from solardesign.catalog import Catalog
from solardesign.project_io import load_project
from solardesign.quote import quotes_for, interactive_html


def test_words():
    assert vnd_in_words(140480000) == "Một trăm bốn mươi triệu bốn trăm tám mươi nghìn đồng"
    assert vnd_in_words(21000) == "Hai mươi mốt nghìn đồng"
    assert vnd_in_words(1025) == "Một nghìn không trăm hai mươi lăm đồng"
    assert vnd_in_words(105) == "Một trăm lẻ năm đồng"


def test_sample_total_matches_namlinh_quote():
    q = build_quote(load_pricebook(), "storage", 10, 6.2)
    assert q.total == 140_480_000
    assert [q.group_total(g) for g in "I II III".split()] == [100_730_000, 17_050_000, 22_700_000]
    assert not q.unverified


def test_no_storage_flags_assumed_prices():
    q = build_quote(load_pricebook(), "no_storage", 7, 4.34)
    assert q.unverified and q.total < 140_480_000


def test_project_quotes_and_html():
    p = load_project("examples/an_house_bac.json")
    qs = quotes_for(p, Catalog.load())
    assert (qs["storage"].n_modules, qs["no_storage"].n_modules) == (10, 7)
    h = interactive_html(p, qs, load_pricebook())
    assert 'id="chk"' in h and "140.480.000" in h and "Giá tạm tính" in h
