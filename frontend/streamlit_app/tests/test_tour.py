from streamlit.testing.v1 import AppTest

from streamlit_app.views.tour import TOUR_STEPS


def test_website_tour_steps_cover_core_workflow():
    assert len(TOUR_STEPS) == 6
    assert [s.step_number for s in TOUR_STEPS] == [1, 2, 3, 4, 5, 6]
    pages = {s.target_page for s in TOUR_STEPS}
    assert {
        "Overview",
        "Hotels & Config",
        "Search Discovery",
        "Qualified Leads",
        "CRM Performance",
        "Billing & Plan",
    }.issubset(pages)


def test_website_tour_next_and_previous_buttons_advance_steps():
    script = """
from streamlit_app.views.tour import render_tour_page
render_tour_page(is_authenticated=False)
"""
    at = AppTest.from_string(script).run()
    assert at.markdown[0].value.startswith("#### Step 1/6:")

    next_btn = next(b for b in at.button if b.label == "Next Step")
    next_btn.click().run()
    assert at.markdown[0].value.startswith("#### Step 2/6:")
    assert at.radio[0].value == "2. Register Hotel Profile, Dates & Keywords"

    next_btn = next(b for b in at.button if b.label == "Next Step")
    next_btn.click().run()
    assert at.markdown[0].value.startswith("#### Step 3/6:")

    prev_btn = next(b for b in at.button if b.label == "Previous Step")
    prev_btn.click().run()
    assert at.markdown[0].value.startswith("#### Step 2/6:")
    assert at.radio[0].value == "2. Register Hotel Profile, Dates & Keywords"


def test_guided_tour_banner_next_and_finish_buttons():
    script = """
import streamlit as st
from streamlit_app.views.tour import render_guided_tour_banner, start_website_tour

if "init_done" not in st.session_state:
    st.session_state["init_done"] = True
    start_website_tour(navigate_to_step_page=True)

render_guided_tour_banner()
"""
    at = AppTest.from_string(script).run()
    assert "Step 1 of 6" in at.markdown[0].value

    next_btn = next(b for b in at.button if b.label == "Next Step")
    next_btn.click().run()
    assert "Step 2 of 6" in at.markdown[0].value
    assert at.session_state["nav_page"] == "Hotels & Config"
    assert at.session_state["main_nav_radio"] == "Hotels & Config"
