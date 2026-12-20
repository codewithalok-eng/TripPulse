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
