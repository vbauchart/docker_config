"""
Serveur MCP Prowlarr sécurisé et épuré pour Hermes Agent.
Transport : Streamable HTTP (/mcp).

Ce serveur est strictement concentré sur l'essentiel :
1. prowlarr_search : Recherche de torrents (avec assainissement total des secrets).
2. prowlarr_grab   : Envoi direct du torrent sélectionné vers Transmission.
"""

import os
import logging
from typing import Any
import httpx
from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("prowlarr-mcp")

PROWLARR_URL = os.getenv("PROWLARR_URL", "http://prowlarr:9696").rstrip("/")
PROWLARR_API_KEY = os.getenv("PROWLARR_API_KEY", "")
PORT = int(os.getenv("PORT", "3000"))
HOST = os.getenv("HOST", "0.0.0.0")

if not PROWLARR_API_KEY:
    logger.warning("ATTENTION : PROWLARR_API_KEY n'est pas définie dans l'environnement !")

# Cache en mémoire : { release_id: release_dict_prowlarr }
SEARCH_CACHE: dict[int, dict[str, Any]] = {}

mcp = FastMCP(
    name="Prowlarr",
    instructions=(
        "Ce serveur MCP permet de rechercher des torrents sur Prowlarr et de déclencher "
        "leur téléchargement vers le client torrent (Transmission). "
        "Flux de travail : "
        "1) prowlarr_search('terme') -> retourne une liste numérotée avec id, titre, taille et seeders. "
        "2) prowlarr_grab(release_id) -> envoie la release choisie directement en téléchargement."
    ),
)


def get_headers() -> dict[str, str]:
    return {
        "X-Api-Key": PROWLARR_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def format_size(bytes_val: int | float | None) -> str:
    """Convertit une taille en octets en format lisible (Go, Mo...)."""
    if not bytes_val or bytes_val <= 0:
        return "Inconnue"
    size = float(bytes_val)
    for unit in ["o", "Ko", "Mo", "Go", "To"]:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} Po"


@mcp.tool
async def prowlarr_search(query: str, limit: int = 15) -> list[dict[str, Any]] | dict[str, str]:
    """Recherche des torrents sur l'ensemble des indexeurs configurés dans Prowlarr.

    Args:
        query: Terme de recherche (nom de film, série, logiciel, album, etc.).
        limit: Nombre maximum de résultats à retourner (défaut: 15, max: 50).

    Returns:
        Liste de résultats épurés (id, titre, taille, seeders, indexeur, âge).
        Toutes les URLs, clés d'API et passkeys sont masqués pour protéger la vie privée.
        Pour télécharger un résultat, appelez prowlarr_grab avec son 'id'.
    """
    if not PROWLARR_API_KEY:
        return {"error": "Clé d'API Prowlarr non configurée."}

    clamped_limit = max(1, min(limit, 50))
    url = f"{PROWLARR_URL}/api/v1/search"
    params = {"query": query, "limit": clamped_limit}

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, headers=get_headers(), params=params, timeout=30.0)
            resp.raise_for_status()
            releases = resp.json()
    except httpx.HTTPError as e:
        logger.error("Erreur lors de la recherche Prowlarr : %s", e)
        return {"error": f"Échec de la communication avec Prowlarr : {e!s}"}

    # Mise à jour du cache local
    SEARCH_CACHE.clear()
    sanitized_results: list[dict[str, Any]] = []

    for idx, r in enumerate(releases[:clamped_limit], start=1):
        SEARCH_CACHE[idx] = r

        age_hours = r.get("ageHours")
        age_str = f"{round(age_hours / 24, 1)} j" if age_hours is not None else "Inconnu"

        sanitized_results.append({
            "id": idx,
            "title": r.get("title", "Sans titre"),
            "size": format_size(r.get("size")),
            "seeders": r.get("seeders", 0),
            "leechers": r.get("leechers", 0),
            "indexer": r.get("indexer", "Inconnu"),
            "protocol": r.get("protocol", "torrent"),
            "age": age_str,
        })

    logger.info("Recherche '%s' : %d résultats mis en cache", query, len(sanitized_results))
    return sanitized_results


@mcp.tool
async def prowlarr_grab(release_id: int) -> dict[str, Any]:
    """Envoie une release trouvée vers le client de téléchargement (Transmission).
    Équivalent direct du bouton de téléchargement dans l'interface Web de Prowlarr.

    Args:
        release_id: Numéro 'id' du résultat retourné par prowlarr_search (ex: 1, 2, 3...).

    Returns:
        Confirmation du succès de l'envoi ou message d'erreur.
    """
    if release_id not in SEARCH_CACHE:
        return {
            "success": False,
            "error": (
                f"L'identifiant #{release_id} n'existe pas dans le cache. "
                "Veuillez d'abord exécuter une recherche avec 'prowlarr_search'."
            ),
        }

    release = SEARCH_CACHE[release_id]
    title = release.get("title", f"Release #{release_id}")
    url = f"{PROWLARR_URL}/api/v1/search"

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, headers=get_headers(), json=release, timeout=30.0)
            resp.raise_for_status()
    except httpx.HTTPError as e:
        logger.error("Erreur lors du Grab de la release #%d : %s", release_id, e)
        return {
            "success": False,
            "error": f"Prowlarr a rejeté la requête de téléchargement : {e!s}",
        }

    logger.info("Grab réussi pour la release #%d ('%s')", release_id, title)
    return {
        "success": True,
        "message": f"La release '{title}' a été envoyée avec succès à votre client de téléchargement.",
    }


if __name__ == "__main__":
    logger.info("Démarrage du serveur MCP Prowlarr épuré en Streamable HTTP sur %s:%d/mcp", HOST, PORT)
    mcp.run(transport="http", host=HOST, port=PORT, path="/mcp")
