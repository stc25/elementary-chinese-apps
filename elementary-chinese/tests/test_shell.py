"""The shell around every page: the base-template footer and the floating back-to-top button."""

import re

HAS_CEDICT_CREDIT = False


def test_footer_has_the_marks_social_links_and_copyright(client):
    html = client.get("/login").get_data(as_text=True)
    assert '<footer class="footer">' in html and "University of Cambridge Language Centre" in html
    assert 'aria-label="Follow us"' in html and html.count("footer-social-link") >= 5
    assert "Language Centre, University of Cambridge. All rights reserved." in html
    assert ("CC-CEDICT" in html) is HAS_CEDICT_CREDIT


def test_external_footer_links_open_safely_and_say_so(client):
    html = client.get("/login").get_data(as_text=True)
    footer = html[html.index('<footer class="footer">'):html.index("</footer>")]
    links = re.findall(r"<a [^>]*>", footer)
    assert links and all('rel="noopener noreferrer"' in a and 'target="_blank"' in a for a in links)
    assert footer.count("(opens in a new tab)") >= len(links)


def test_footer_assets_are_served(client):
    html = client.get("/login").get_data(as_text=True)
    urls = set(re.findall(r'(?:src|href)="([^"#]*/img/footer/[^"#]+)(?:#[^"]*)?"', html))
    assert len(urls) >= 4
    for url in urls:
        assert client.get(url).status_code == 200, url


def test_back_to_top_button_is_on_every_page(client):
    html = client.get("/login").get_data(as_text=True)
    assert re.search(r'<button type="button" class="back-to-top" data-back-to-top aria-label="Back to top">', html)
