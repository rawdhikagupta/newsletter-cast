from datetime import date
from email.message import EmailMessage

from newsletter_cast import html_to_text, imap_date, is_newsletter, message_text, same_name


def test_same_name_ignores_apostrophe_style_and_case():
    assert same_name("Radhika’s mini", "radhika's Mini")
    assert not same_name("Radhika’s mini", "Living Room")


def make_msg(sender="news@example.com", unsubscribe=True, html=None, plain=None):
    msg = EmailMessage()
    msg["From"] = sender
    msg["Subject"] = "Today"
    if unsubscribe:
        msg["List-Unsubscribe"] = "<mailto:unsub@example.com>"
    if plain:
        msg.set_content(plain)
    if html:
        msg.add_alternative(html, subtype="html") if plain else msg.set_content(html, subtype="html")
    return msg


def test_html_to_text_drops_scripts_and_styles():
    html = "<html><head><title>x</title><style>p{}</style></head><body><p>Hello</p><script>evil()</script> <b>world</b></body></html>"
    assert html_to_text(html) == "Hello world"


def test_imap_date_is_english_regardless_of_locale():
    assert imap_date(date(2026, 3, 5)) == "05-Mar-2026"


def test_is_newsletter():
    assert is_newsletter(make_msg(plain="hi"))
    assert not is_newsletter(make_msg(unsubscribe=False, plain="hi"))
    # explicit sender list overrides the header heuristic
    assert is_newsletter(make_msg(unsubscribe=False, plain="hi"), senders=["example.com"])
    assert not is_newsletter(make_msg(plain="hi"), senders=["other.com"])


def test_message_text_prefers_plain_then_html():
    assert message_text(make_msg(plain="plain body", html="<p>html body</p>")) == "plain body"
    assert message_text(make_msg(html="<p>html <i>body</i></p>")) == "html body"


def test_summarize_local_is_map_reduce_and_trims():
    import newsletter_cast as nc

    calls = []
    real = nc.ollama_chat
    nc.ollama_chat = lambda system, user: calls.append((system, user)) or f"note{len(calls)}"
    try:
        news = [{"from": "a", "subject": "A", "body": "x" * (nc.LOCAL_MAX_CHARS + 100)},
                {"from": "b", "subject": "B", "body": "short"}]
        assert nc.summarize_local(news) == "note3"
    finally:
        nc.ollama_chat = real
    assert len(calls) == 3  # one note per newsletter + one briefing
    assert "x" * (nc.LOCAL_MAX_CHARS + 1) not in calls[0][1]
    assert calls[2][0] == nc.SYSTEM_PROMPT and "note1" in calls[2][1] and "note2" in calls[2][1]
    assert calls[2][1].startswith("Newsletter count: 2")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("all tests passed")
