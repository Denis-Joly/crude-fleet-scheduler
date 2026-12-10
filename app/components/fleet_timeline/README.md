# fleet_timeline component

This React component displays sample vessels and a time horizon supplied by
the Streamlit app. Change the horizon slider to see the component receive
updated values from Python.

## Local dev

```bash
cd app/components/fleet_timeline
npm install
npm run dev            # Vite dev server on :3001
```

In a second terminal from the repo root:

```bash
FLEET_TIMELINE_DEV=1 streamlit run streamlit_app.py
```

`FLEET_TIMELINE_DEV=1` flips the component to load from the Vite dev server
(hot reload). Unset it (or run `streamlit run …` normally) to serve the
committed `build/` bundle — that's what Streamlit Cloud uses.

## Before pushing

Rebuild and commit so the deployed version stays in sync:

```bash
npm run build
git add build/ && git commit -m "rebuild fleet_timeline bundle"
```
