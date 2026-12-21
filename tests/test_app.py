"""Smoke tests for the Streamlit app (skipped if Streamlit is not installed)."""

import os

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")


def test_app_runs_without_errors():
    at = st_testing.AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "0–100 km/h" in labels


def test_changing_mass_changes_result():
    at = st_testing.AppTest.from_file(APP, default_timeout=60).run()
    before = next(m.value for m in at.metric if m.label == "0–100 km/h")
    at.slider(key="w_mass").set_value(1600).run()
    assert not at.exception
    after = next(m.value for m in at.metric if m.label == "0–100 km/h")
    assert float(after.split()[0]) > float(before.split()[0])


def test_every_preset_loads():
    at = st_testing.AppTest.from_file(APP, default_timeout=60).run()
    for name in at.sidebar.selectbox[0].options:
        at.sidebar.selectbox[0].select(name).run()
        assert not at.exception, name


def test_sweep_button_runs():
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    at.button[0].click().run()
    assert not at.exception
    assert len(at.get("plotly_chart")) >= 4   # run, force, engine, sweep
