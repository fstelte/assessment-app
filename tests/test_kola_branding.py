from __future__ import annotations

from flask import render_template

from scaffold.extensions import db


def test_login_page_shows_kola_title_logo_and_icons(client):
    html = client.get("/auth/login").get_data(as_text=True)

    assert "<title>Sign in · Kola</title>" in html
    assert 'alt="Kola"' in html
    assert "brand/kola-logo-donker.svg" in html
    assert "brand/favicon.svg" in html
    assert "brand/site.webmanifest" in html


def test_nav_uses_dark_logo_by_default(client, login):
    html = client.get("/").get_data(as_text=True)

    assert "brand/kola-logo-donker.svg" in html


def test_nav_uses_light_logo_for_light_theme_user(client, login):
    login.theme_preference = "light"
    db.session.commit()

    html = client.get("/").get_data(as_text=True)

    assert "brand/kola-logo.svg" in html
    assert "brand/kola-logo-donker.svg" not in html


def test_brand_assets_are_served(client):
    for path in (
        "/static/brand/favicon.svg",
        "/static/brand/site.webmanifest",
        "/static/fonts/Inter-Variable.woff2",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        response.close()


def test_forbidden_page_links_favicon(app):
    with app.test_request_context("/"):
        html = render_template("errors/forbidden.html")

    assert "brand/favicon.svg" in html
