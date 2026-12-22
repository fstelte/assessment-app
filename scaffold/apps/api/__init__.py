"""Read-only public API (feature 20261222-082115-description-create-api).

The API runs in its own process through ``scaffold.create_api_app()``. This
package deliberately has no ``register()`` and is not listed in the default
app modules, so the web app never serves the API routes; it only imports the
``ApiToken`` model (see ``scaffold.models``) for migrations and the admin UI.
"""
