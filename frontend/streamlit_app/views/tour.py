from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class TourStep:
    step_number: int
    title: str
    target_page: str
    headline: str
    what_it_does: str
    action_checklist: tuple[str, ...]
    example_insight: str


TOUR_STEPS: tuple[TourStep, ...] = (
    TourStep(
        step_number=1,
        title="Welcome & Business Overview",
        target_page="Overview",
        headline="Turn Public Tour Announcements into Qualified Hotel Group Bookings",
        what_it_does=(
            "Continuously discovers tour packages & group travel posts across websites and "
            "social platforms (YouTube, Facebook, blogs) for your hotel city, then ranks them "
            "by confirmed overnight stay need and extracted business contact readiness."
        ),
        action_checklist=(
            "Review real-time discovery KPIs: high-priority leads, confirmed overnight stays, and phone/email coverage.",
            "Compare confirmed bookings and revenue attribution across all properties in your organization.",
        ),
        example_insight="Hotel Nexus (Lucknow) tracks incoming winter group tours before organizers book elsewhere.",
    ),
    TourStep(
        step_number=2,
        title="Register Hotel Profile, Dates & Keywords",
        target_page="Hotels & Config",
        headline="Tell the AI Engine Where Your Hotel Operates & Which Groups Fit Best",
        what_it_does=(
            "Configure your hotel city, Charbagh/landmark proximity, total rooms, max group capacity, "
            "target travel dates, corridor cities (e.g. Ayodhya, Varanasi), and discovery keywords."
        ),
        action_checklist=(
            "Open 'Hotels & Config' and verify your city, state, and nearby landmark.",
            "Set target dates (e.g. 20–30 Dec 2026), min/max group size (5–40), and nearby corridor cities.",
        ),
        example_insight="Configured nearby hubs automatically generate corridor queries like 'Ayodhya tour via Lucknow'.",
    ),
    TourStep(
        step_number=3,
        title="Discover Leads Across Websites & Social Sites",
        target_page="Search Discovery",
        headline="Run Multi-Source Discovery on Web Search & Authorized Social APIs",
        what_it_does=(
            "Select active Web Search sources (Google CSE / Serper / Mock Web) and Social/Video APIs "
            "(YouTube Data API v3 / Mock Social) to run deduplicated searches and polite content collection."
        ),
        action_checklist=(
            "Pick your hotel and check both Web Search and Social discovery sources.",
            "Click 'Run Discovery Search Now' and inspect generated queries and collected source URLs below.",
        ),
        example_insight="Combines agency package pages with YouTube video descriptions and public social group posts.",
    ),
    TourStep(
        step_number=4,
        title="Inspect Evidence, Overnight Need & Contacts",
        target_page="Qualified Leads",
        headline="Verify Grounded AI Evidence — Never Fabricated Overnight Claims",
        what_it_does=(
            "Strict Pydantic + evidence verification separates groups merely passing through Lucknow "
            "(EXPLICITLY_TRAVEL_THROUGH / UNKNOWN) from confirmed overnight stays (CONFIRMED_OVERNIGHT)."
        ),
        action_checklist=(
            "Filter leads by Priority Tier, Overnight Stay, Phone/WhatsApp, or Email.",
            "Select a lead to inspect its 0–100 score breakdown, verbatim itinerary evidence, and organizer contacts.",
        ),
        example_insight="YouTube 'Awadh Yatra Vlogs' (30 pax, Night 1 Lucknow) scores higher than transit-only listings.",
    ),
    TourStep(
        step_number=5,
        title="Assign Sales Team & Convert Bookings",
        target_page="CRM Performance",
        headline="Move High-Priority Organizers From Contacted to Confirmed Booking",
        what_it_does=(
            "Assign qualified leads to sales executives, log phone/WhatsApp/email outreach attempts, "
            "update CRM stages, record confirmed INR booking values, and monitor team conversion rates."
        ),
        action_checklist=(
            "Assign a HIGH_PRIORITY lead and log outreach calls or WhatsApp follow-ups on 'Qualified Leads'.",
            "Track executive-level conversion rates and confirmed booking value on 'CRM Performance'.",
        ),
        example_insight="Only lawfully collected public business contact numbers are surfaced for manual sales outreach.",
    ),
    TourStep(
        step_number=6,
        title="Export Excel Reports & Track Plan Quotas",
        target_page="Billing & Plan",
        headline="Download Filtered .xlsx Lead Sheets & Monitor SaaS Usage Quotas",
        what_it_does=(
            "Export filtered leads (with contacts, route classification, and score reasons) to Excel, "
            "and manage subscription plan quotas (`STARTER`, `PROFESSIONAL`, `ENTERPRISE`)."
        ),
        action_checklist=(
            "Use 'Export Filtered Excel (.xlsx)' on Qualified Leads to download sales-ready spreadsheets.",
            "Review monthly search and AI extraction consumption on 'Billing & Plan'.",
        ),
        example_insight="Database-driven subscription limits enforce fair monthly usage per tenant organization.",
    ),
)

TOUR_STEP_LABELS: tuple[str, ...] = tuple(
    f"{step.step_number}. {step.title}" for step in TOUR_STEPS
)


def set_tour_step(new_idx: int, *, navigate_page: bool = False) -> int:
    """
    Update tour step index and keep radio/navigation widget state synchronized.

    Streamlit ignores `index=` once a widget `key` exists in `session_state`, so
    `on_click` callbacks update the radio keys directly prior to the next rerun.
    """
    bounded = max(0, min(int(new_idx), len(TOUR_STEPS) - 1))
    label = TOUR_STEP_LABELS[bounded]
    st.session_state["tour_step_idx"] = bounded
    st.session_state["public_tour_step_radio"] = label
    st.session_state["auth_tour_step_radio"] = label
    if navigate_page:
        target = TOUR_STEPS[bounded].target_page
        st.session_state["nav_page"] = target
        st.session_state["main_nav_radio"] = target
    return bounded


def _on_tour_radio_change(radio_key: str) -> None:
    chosen = st.session_state.get(radio_key)
    if chosen in TOUR_STEP_LABELS:
        set_tour_step(TOUR_STEP_LABELS.index(chosen))


def _launch_live_step_banner(step_idx: int) -> None:
    st.session_state["tour_active"] = True
    set_tour_step(step_idx, navigate_page=True)


def _finish_tour_banner() -> None:
    st.session_state["tour_active"] = False
    st.session_state["tour_completed_notice"] = True


def start_website_tour(*, navigate_to_step_page: bool = False) -> None:
    st.session_state["tour_active"] = True
    st.session_state["tour_completed_notice"] = False
    set_tour_step(0, navigate_page=navigate_to_step_page)


def stop_website_tour() -> None:
    st.session_state["tour_active"] = False


def render_guided_tour_banner() -> None:
    """Render an interactive top-of-page product walkthrough banner when the tour is active."""
    if st.session_state.pop("tour_completed_notice", False):
        st.success("Website tour completed! You are ready to discover and convert hotel leads.")

    if not st.session_state.get("tour_active", False):
        return

    idx = max(0, min(int(st.session_state.get("tour_step_idx", 0)), len(TOUR_STEPS) - 1))
    step = TOUR_STEPS[idx]
    total = len(TOUR_STEPS)

    with st.container(border=True):
        top_left, top_right = st.columns([5, 1])
        top_left.markdown(f"### Guided Website Tour — Step {step.step_number} of {total}: {step.title}")
        top_right.button(
            "Close Tour",
            key=f"tour_close_{idx}",
            on_click=stop_website_tour,
        )

        st.progress((idx + 1) / total)
        st.markdown(f"**{step.headline}** — {step.what_it_does}")
        st.caption(f"Example (Hotel Nexus, Lucknow): {step.example_insight}")

        b1, b2, b3, b4 = st.columns([1, 1.5, 1, 2])
        b1.button(
            "Previous",
            disabled=(idx == 0),
            key=f"tour_prev_{idx}",
            on_click=set_tour_step,
            args=(idx - 1,),
            kwargs={"navigate_page": True},
        )

        b2.button(
            f"Open '{step.target_page}'",
            key=f"tour_open_{idx}",
            on_click=set_tour_step,
            args=(idx,),
            kwargs={"navigate_page": True},
        )

        if idx < total - 1:
            b3.button(
                "Next Step",
                type="primary",
                key=f"tour_next_{idx}",
                on_click=set_tour_step,
                args=(idx + 1,),
                kwargs={"navigate_page": True},
            )
        else:
            b3.button(
                "Finish Tour",
                type="primary",
                key=f"tour_finish_{idx}",
                on_click=_finish_tour_banner,
            )

        with b4.expander("Step Checklist"):
            for item in step.action_checklist:
                st.write(f"- {item}")


def render_tour_page(*, is_authenticated: bool = True) -> None:
    """Full interactive Website Tour view (also available to visitors before signing in)."""
    st.subheader("Interactive Product Tour — How TripPulse Works")
    st.caption(
        "Explore the 6-step AI lead discovery, overnight qualification, and CRM booking workflow "
        "using Hotel Nexus (Lucknow) as the live reference example."
    )

    step_titles = list(TOUR_STEP_LABELS)
    idx = max(0, min(int(st.session_state.get("tour_step_idx", 0)), len(TOUR_STEPS) - 1))
    radio_key = "public_tour_step_radio" if not is_authenticated else "auth_tour_step_radio"
    if radio_key not in st.session_state or st.session_state[radio_key] not in step_titles:
        st.session_state[radio_key] = step_titles[idx]

    st.radio(
        "Select a Tour Step",
        options=step_titles,
        horizontal=True,
        key=radio_key,
        on_change=_on_tour_radio_change,
        kwargs={"radio_key": radio_key},
    )

    idx = max(0, min(int(st.session_state.get("tour_step_idx", 0)), len(TOUR_STEPS) - 1))
    step = TOUR_STEPS[idx]

    with st.container(border=True):
        st.markdown(f"#### Step {step.step_number}/{len(TOUR_STEPS)}: {step.headline}")
        st.write(step.what_it_does)

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**What to do here**")
            for item in step.action_checklist:
                st.write(f"- {item}")
        with c2:
            st.markdown("**Hotel Nexus (Lucknow) Example**")
            st.info(step.example_insight)

        nav_col1, nav_col2, nav_col3 = st.columns([1, 1, 2])
        nav_col1.button(
            "Previous Step",
            disabled=(idx == 0),
            key=f"page_prev_{is_authenticated}_{idx}",
            on_click=set_tour_step,
            args=(idx - 1,),
        )
        nav_col2.button(
            "Next Step",
            disabled=(idx >= len(TOUR_STEPS) - 1),
            type="primary",
            key=f"page_next_{is_authenticated}_{idx}",
            on_click=set_tour_step,
            args=(idx + 1,),
        )
        if is_authenticated:
            nav_col3.button(
                f"Launch Live '{step.target_page}' Screen with Tour Banner",
                key=f"page_launch_{idx}",
                on_click=_launch_live_step_banner,
                args=(idx,),
            )

    st.markdown("#### End-to-End Value Chain")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("1. Multi-Source Discovery", "Web + Social", "Google / Serper / YouTube / FB")
    m2.metric("2. Evidence-Backed AI", "0–100 Score", "Overnight vs Transit check")
    m3.metric("3. Actionable Outreach", "Verified Contacts", "Phone, WhatsApp, Email, Social")
    m4.metric("4. Revenue Attribution", "CRM + .xlsx", "Confirmed booking tracking")
