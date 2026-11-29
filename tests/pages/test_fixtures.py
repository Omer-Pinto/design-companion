def test_the_map_page_opens_in_a_headless_browser(page, server_url):
    page.goto(f"{server_url}/map/")
    assert page.title()
