from fonnte_handler import normalize_number
from security import Deduper, RateLimiter, mask_number, safe_equal


def test_mask():
    assert mask_number('6281246427185') == '62812****7185'
    assert mask_number('123') == '***'


def test_safe_equal():
    assert safe_equal('a', 'a') and not safe_equal('a', 'b') and not safe_equal('', 'x')


def test_normalize_number():
    assert normalize_number('0812-3456') == '628123456'
    assert normalize_number('+62 812 3456') == '628123456'
    assert normalize_number('whatsapp:+628123456') == '628123456'


def test_rate_limiter_and_deduper():
    r = RateLimiter(2, 60)
    assert r.allow('a') and r.allow('a') and not r.allow('a') and r.allow('b')
    d = Deduper(content_ttl=60)
    assert not d.seen(None, 's', 'x') and d.seen(None, 's', 'x') and not d.seen(None, 's', 'y')
