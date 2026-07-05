"""Point d'entrée ASGI : `uvicorn helixrag_api.asgi:app`.

Séparé de main.py pour que l'import de create_app ne déclenche pas le
chargement de la configuration (fail-fast) dans les tests.
"""

from helixrag_api.main import create_app

app = create_app()
