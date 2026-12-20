"""The example page 「問 agent 範例」 in the left menu (docs/design/page-question.md, section 8)."""

from clients import this_computer


def menu():
    return this_computer().get("/stage/pages.json").json()


def test_the_stage_is_still_the_first_page():
    assert menu()[0] == {"title": "舞台", "file": "index.html", "icon": "home"}


def test_the_menu_has_the_example_page_and_it_opens():
    page, = [page for page in menu() if page["title"] == "問 agent 範例"]
    response = this_computer().get("/stage/" + page["file"])
    assert response.status_code == 200
    assert "<title>問 agent 範例</title>" in response.text
