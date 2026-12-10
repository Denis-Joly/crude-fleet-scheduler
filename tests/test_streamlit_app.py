"""The public app must rerun the dispatch decision when the loading window changes."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_deadline_changes_the_ship_and_price():
    root = Path(__file__).resolve().parents[1]
    page = AppTest.from_file(str(root / "streamlit_app.py")).run(timeout=30)
    for day, decision, cost, fee in (
        (8, "Hire Atlantic Voyager", "$1,500,000", "$0"),
        (26, "Reuse Nordic Dawn", "$1,400,000", "$200,000"),
        (33, "Reuse Nordic Dawn", "$1,200,000", "$0"),
    ):
        page.radio[0].set_value(day).run()
        assert not page.exception
        assert page.subheader[0].value == decision
        assert page.metric[0].value == cost
        assert page.metric[2].value == fee
        assert page.get("plotly_chart")
