"""Public, solver-backed fleet dispatch demonstration."""

import plotly.graph_objects as go
import streamlit as st
from app.dispatch_demo import DAWN, DEADLINES, FLEET, LATE_FEE, QUOTES, SAILING_DAYS, VOYAGER, plan

st.set_page_config(page_title="Crude fleet scheduler", page_icon="🚢")


@st.cache_data(show_spinner="Finding the cheapest schedules…")
def demo_plans():
    # A single cache entry shares the three small solves across visitor sessions.
    return {day: plan(day) for day in DEADLINES}


st.title("Crude fleet scheduler")
st.write(
    "Two crude cargoes need to cross the Atlantic. Nordic Dawn must carry the larger one. "
    "Choose when the second cargo is due to see whether it pays to wait for her return "
    "or hire Atlantic Voyager."
)
deadline = st.radio(
    "Last day to load Cargo B without a fee",
    DEADLINES,
    horizontal=True,
    format_func=lambda day: f"Day {day}",
)
result = demo_plans()[deadline]
if result.status != "optimal":
    st.error("The solver could not find an optimal schedule for this loading window.")
    st.stop()

ship, cargo_b = next(
    (FLEET[s.vessel_imo], v) for s in result.schedules for v in s.voyages if v.cargo_id == "Cargo B"
)
delay = round(cargo_b.demurrage_days)
st.subheader(f"Hire {ship.name}" if ship == VOYAGER else f"Reuse {ship.name}")
if ship == VOYAGER:
    st.write(
        "A second ship can load Cargo B on time. Waiting for Nordic Dawn would cost more in late fees."
    )
elif delay:
    st.write(
        f"Cargo B loads {delay} days late. Paying the late fee costs less than hiring a second ship."
    )
else:
    st.write(
        "Nordic Dawn has time to return and load Cargo B within its window. One ship covers both voyages."
    )

for col, label, value in zip(
    st.columns(3),
    ("Minimum total cost", "Voyages", "Late fees"),
    (result.total_cost_usd, result.voyage_cost_usd, result.demurrage_cost_usd),
    strict=True,
):
    col.metric(label, f"${value:,.0f}")

st.subheader("Voyage schedule")
fig = go.Figure()
for schedule in result.schedules:
    name = FLEET[schedule.vessel_imo].name
    for index, voyage in enumerate(schedule.voyages):
        start, end = voyage.load_start_day, voyage.discharge_complete_day
        if index:
            returned_from = schedule.voyages[index - 1].discharge_complete_day
            fig.add_bar(
                y=[name],
                x=[SAILING_DAYS],
                base=[returned_from],
                orientation="h",
                marker_color="#c4ced6",
                text="Return",
                textposition="inside",
                textfont_color="#172737",
                hovertemplate="Empty return · 14 days<extra></extra>",
            )
        fig.add_bar(
            y=[name],
            x=[end - start],
            base=[start],
            orientation="h",
            marker_color="#275b83" if voyage.cargo_id == "Cargo A" else "#08776f",
            text=voyage.cargo_id,
            textposition="inside",
            textfont_color="white",
            hovertemplate=f"{voyage.cargo_id} · {name}<br>Load day {start:.0f} · Finish day {end:.0f}<extra></extra>",
        )
fig.add_vline(
    x=deadline,
    line_dash="dot",
    line_color="#985222",
    annotation_text=f"B due · day {deadline}",
    annotation_position="top right",
)
fig.update_layout(
    barmode="overlay",
    showlegend=False,
    height=205,
    margin=dict(l=0, r=2, t=30, b=0),
    bargap=0.35,
    xaxis=dict(title="Day from start", range=[0, 52], dtick=10, fixedrange=True),
    yaxis=dict(
        categoryorder="array",
        categoryarray=[VOYAGER.name, DAWN.name],
        range=[-0.5, 1.5],
        fixedrange=True,
    ),
)
st.plotly_chart(fig, config={"displayModeBar": False})
st.caption(
    f"Cargo B loads on {ship.name} on day {cargo_b.load_start_day:.0f} and finishes unloading on day {cargo_b.discharge_complete_day:.0f}."
)

with st.expander("Scenario and costs"):
    st.write(
        "This synthetic example uses two terminals and fixed freight quotes. Cargo A is "
        "2 million barrels and only Nordic Dawn can carry it. Cargo B is 900,000 barrels "
        "and fits either vessel. Both ships start at the loading terminal. A voyage takes "
        "14 days at sea plus two days in port. The empty return takes another 14 days."
    )
    st.write(
        f"Each voyage costs \\${QUOTES[DAWN.imo]:,} on Nordic Dawn or \\${QUOTES[VOYAGER.imo]:,} "
        f"on Atlantic Voyager. Loading after a cargo’s window costs \\${LATE_FEE:,} per day. "
        "The Level 2 scheduling model uses HiGHS to minimise the sum of voyage costs and late fees."
    )
st.markdown(
    "[Explore the separate language-model experiment on GitHub](https://github.com/Denis-Joly/crude-fleet-scheduler/tree/main/experiments/dispatch_formulation)"
)
