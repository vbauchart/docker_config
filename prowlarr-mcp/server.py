"""
Serveur MCP Prowlarr & Transmission pour Hermes Agent.
Transport : Streamable HTTP (/mcp).

Ce serveur regroupe :
1. Prowlarr : Recherche de torrents et envoi direct vers le client de téléchargement.
2. Transmission : Gestion directe des torrents (liste, statut, arrêt/reprise, déplacement, ajout).
"""

import base64
import logging
import os
from pathlib import Path
from typing import Any, Literal
import httpx
from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("prowlarr-mcp")

# Configuration Prowlarr
PROWLARR_URL = os.getenv("PROWLARR_URL", "http://prowlarr:9696").rstrip("/")
PROWLARR_API_KEY = os.getenv("PROWLARR_API_KEY", "")

# Configuration Transmission
TRANSMISSION_URL = os.getenv(
    "TRANSMISSION_URL",
    os.getenv("TRANSMISSION_RPC_URL", "http://transmission:9091/transmission/rpc"),
).rstrip("/")
TRANSMISSION_USER = os.getenv("TRANSMISSION_USER", "transmission")
TRANSMISSION_PASSWORD = os.getenv("TRANSMISSION_PASSWORD", "")
TRANSMISSION_DOWNLOAD_DIR = os.getenv(
    "TRANSMISSION_DOWNLOAD_DIR",
    "/var/lib/transmission-daemon/downloads",
).rstrip("/")

ALLOWED_DOWNLOAD_CATEGORIES = ("films", "kids", "series", "musique")
DownloadCategory = Literal["films", "kids", "series", "musique"]

PORT = int(os.getenv("PORT", "3000"))
HOST = os.getenv("HOST", "0.0.0.0")

if not PROWLARR_API_KEY:
    logger.warning("ATTENTION : PROWLARR_API_KEY n'est pas définie dans l'environnement !")

# Cache Prowlarr en mémoire : { release_id: release_dict_prowlarr }
SEARCH_CACHE: dict[int, dict[str, Any]] = {}

TRANSMISSION_STATUS_MAP = {
    0: "Stoppé",
    1: "En attente de vérification",
    2: "Vérification",
    3: "En attente de téléchargement",
    4: "Téléchargement",
    5: "En attente de partage",
    6: "Partage (Seeding)",
}

mcp = FastMCP(
    name="Prowlarr-Transmission",
    instructions=(
        "Ce serveur MCP permet de rechercher des torrents sur Prowlarr et de piloter "
        "directement le client de téléchargement Transmission.\n"
        "Répertoires de téléchargement autorisés : 'films', 'kids', 'series', 'musique'.\n"
        "Fonctionnalités Prowlarr :\n"
        "1) prowlarr_search('terme') -> liste les releases trouvées avec leur ID.\n"
        "2) prowlarr_grab(release_id) -> envoie la release sélectionnée à Transmission.\n"
        "Fonctionnalités Transmission :\n"
        "3) transmission_list_torrents() -> liste les torrents en cours, progression, statut, vitesse et dossier.\n"
        "4) transmission_stop_torrent([ids]) -> stoppe (met en pause) un ou plusieurs torrents.\n"
        "5) transmission_start_torrent([ids]) -> démarre ou reprend un ou plusieurs torrents.\n"
        "6) transmission_set_location([ids], location, move) -> change l'emplacement vers 'films', 'kids', 'series' ou 'musique'.\n"
        "7) transmission_add_torrent(torrent, download_dir) -> ajoute et démarre un torrent (fichier .torrent, magnet ou URL).\n"
        "8) transmission_remove_torrent([ids], delete_data) -> supprime un ou plusieurs torrents (avec suppression des données par défaut).\n"
        "9) transmission_verify_torrent([ids]) -> vérifie l'intégrité des données locales d'un ou plusieurs torrents."
    ),
)


class TransmissionClient:
    """Client RPC pour Transmission gérant l'authentification et les jetons CSRF (409)."""

    def __init__(self, url: str, user: str = "", password: str = ""):
        self.url = url
        self.auth = httpx.BasicAuth(user, password) if (user or password) else None
        self.session_id: str | None = None

    async def call(self, method: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"method": method}
        if arguments is not None:
            payload["arguments"] = arguments

        headers = {"Content-Type": "application/json"}
        if self.session_id:
            headers["X-Transmission-Session-Id"] = self.session_id

        async with httpx.AsyncClient(auth=self.auth, timeout=30.0) as client:
            resp = await client.post(self.url, json=payload, headers=headers)

            if resp.status_code == 409:
                self.session_id = resp.headers.get("X-Transmission-Session-Id")
                if not self.session_id:
                    raise RuntimeError("En-tête X-Transmission-Session-Id absent de la réponse HTTP 409.")
                headers["X-Transmission-Session-Id"] = self.session_id
                resp = await client.post(self.url, json=payload, headers=headers)

            resp.raise_for_status()
            data = resp.json()
            if data.get("result") != "success":
                raise RuntimeError(f"Échec RPC Transmission : {data.get('result', 'Inconnu')}")
            return data.get("arguments", {})


transmission = TransmissionClient(
    url=TRANSMISSION_URL,
    user=TRANSMISSION_USER,
    password=TRANSMISSION_PASSWORD,
)


def get_prowlarr_headers() -> dict[str, str]:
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


def format_speed(bytes_per_sec: int | float | None) -> str:
    """Convertit une vitesse en octets/sec en format lisible."""
    if not bytes_per_sec or bytes_per_sec <= 0:
        return "0 o/s"
    return f"{format_size(bytes_per_sec)}/s"


def format_eta(seconds: int | None) -> str:
    """Convertit une durée ETA en secondes en format lisible."""
    if seconds is None or seconds < 0:
        return "Inconnu"
    if seconds == 0:
        return "Terminé"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    d, h = divmod(h, 24)
    if d > 0:
        return f"{d}j {h}h"
    if h > 0:
        return f"{h}h {m}min"
    if m > 0:
        return f"{m}min {s}s"
    return f"{s}s"


def resolve_download_dir(category: str) -> str:
    """Valide et résout le chemin absolu pour une catégorie de téléchargement autorisée."""
    clean = category.strip().rstrip("/")
    folder = os.path.basename(clean)
    if folder not in ALLOWED_DOWNLOAD_CATEGORIES:
        raise ValueError(
            f"Répertoire '{category}' non autorisé. "
            f"Les répertoires autorisés sont strictement : {', '.join(ALLOWED_DOWNLOAD_CATEGORIES)}."
        )
    return f"{TRANSMISSION_DOWNLOAD_DIR}/{folder}"


def extract_tracker_error(tracker_stats: list[dict[str, Any]]) -> str | None:
    """Détecte si les trackers d'un torrent sont injoignables et retourne un message explicatif."""
    if not tracker_stats:
        return None

    tracker_errors: list[str] = []
    any_succeeded = False

    for tr in tracker_stats:
        has_announced = tr.get("hasAnnounced", tr.get("has_announced", False))
        if not has_announced:
            continue

        succeeded = tr.get("lastAnnounceSucceeded", tr.get("last_announce_succeeded", False))
        timed_out = tr.get("lastAnnounceTimedOut", tr.get("last_announce_timed_out", False))
        result = str(tr.get("lastAnnounceResult", tr.get("last_announce_result", ""))).strip()
        host = tr.get("host", "")

        if succeeded and (not result or result.lower() == "success"):
            any_succeeded = True
            continue

        if timed_out:
            tracker_errors.append(f"Délai d'attente dépassé ({host})" if host else "Délai d'attente dépassé")
        elif not succeeded or (result and result.lower() != "success"):
            if result:
                tracker_errors.append(f"{result} ({host})" if host else result)
            else:
                tracker_errors.append(f"Injoignable ({host})" if host else "Injoignable")

    # Si aucun tracker n'a pu être joint avec succès et qu'au moins une tentative a échoué
    if not any_succeeded and tracker_errors:
        return f"Tracker injoignable : {tracker_errors[0]}"

    return None


# ==============================================================================
# Outils Prowlarr
# ==============================================================================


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
            resp = await client.get(url, headers=get_prowlarr_headers(), params=params, timeout=30.0)
            resp.raise_for_status()
            releases = resp.json()
    except httpx.HTTPError as e:
        logger.error("Erreur lors de la recherche Prowlarr : %s", e)
        return {"error": f"Échec de la communication avec Prowlarr : {e!s}"}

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
            resp = await client.post(url, headers=get_prowlarr_headers(), json=release, timeout=30.0)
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


# ==============================================================================
# Outils Transmission
# ==============================================================================


@mcp.tool
async def transmission_list_torrents() -> list[dict[str, Any]] | dict[str, str]:
    """Liste l'ensemble des torrents gérés par Transmission avec leur statut détaillé.

    Returns:
        Liste des torrents contenant : id, nom, statut, progression (%), taille,
        vitesses (download/upload), ratio, dossier de destination et estimation (ETA).
    """
    fields = [
        "id",
        "name",
        "status",
        "percentDone",
        "totalSize",
        "rateDownload",
        "rateUpload",
        "uploadRatio",
        "downloadDir",
        "eta",
        "errorString",
        "trackerStats",
        "recheckProgress",
    ]

    try:
        data = await transmission.call("torrent-get", {"fields": fields})
    except Exception as e:
        logger.error("Erreur lors de la récupération des torrents Transmission : %s", e)
        return {"error": f"Échec de la communication avec Transmission : {e!s}"}

    torrents = data.get("torrents", [])
    results: list[dict[str, Any]] = []

    for t in torrents:
        status_code = t.get("status", 0)
        status_label = TRANSMISSION_STATUS_MAP.get(status_code, f"Inconnu ({status_code})")
        if status_code == 2:
            recheck = round(t.get("recheckProgress", 0.0) * 100, 1)
            percent_str = f"{recheck}% (vérification)"
        else:
            percent = round(t.get("percentDone", 0.0) * 100, 1)
            percent_str = f"{percent}%"

        base_error = t.get("errorString") or None
        tracker_error = extract_tracker_error(t.get("trackerStats", []))

        if base_error and tracker_error:
            if tracker_error.lower() in base_error.lower() or base_error.lower() in tracker_error.lower():
                final_error = base_error
            else:
                final_error = f"{base_error} | {tracker_error}"
        else:
            final_error = base_error or tracker_error

        results.append({
            "id": t["id"],
            "name": t.get("name", "Sans nom"),
            "status": status_label,
            "percent_done": percent_str,
            "size": format_size(t.get("totalSize")),
            "download_rate": format_speed(t.get("rateDownload")),
            "upload_rate": format_speed(t.get("rateUpload")),
            "upload_ratio": round(t.get("uploadRatio", 0.0), 2),
            "download_dir": t.get("downloadDir", ""),
            "eta": format_eta(t.get("eta")),
            "error": final_error,
        })

    logger.info("Transmission : %d torrents récupérés", len(results))
    return results


@mcp.tool
async def transmission_stop_torrent(torrent_ids: list[int]) -> dict[str, Any]:
    """Arrête (met en pause) un ou plusieurs torrents dans Transmission.

    Args:
        torrent_ids: Liste des identifiants (IDs) des torrents à stopper (ex: [1] ou [1, 2]).

    Returns:
        Confirmation de l'arrêt des torrents ou message d'erreur.
    """
    ids = [torrent_ids] if isinstance(torrent_ids, int) else torrent_ids
    if not ids:
        return {"success": False, "error": "Aucun identifiant de torrent spécifié."}

    try:
        await transmission.call("torrent-stop", {"ids": ids})
    except Exception as e:
        logger.error("Erreur lors de l'arrêt des torrents %s : %s", ids, e)
        return {"success": False, "error": f"Échec de l'arrêt des torrents : {e!s}"}

    logger.info("Torrents arrêtés : %s", ids)
    return {"success": True, "message": f"Torrent(s) {ids} arrêté(s) avec succès."}


@mcp.tool
async def transmission_start_torrent(torrent_ids: list[int]) -> dict[str, Any]:
    """Démarre ou reprend un ou plusieurs torrents arrêtés dans Transmission.

    Args:
        torrent_ids: Liste des identifiants (IDs) des torrents à démarrer (ex: [1] ou [1, 2]).

    Returns:
        Confirmation du démarrage des torrents ou message d'erreur.
    """
    ids = [torrent_ids] if isinstance(torrent_ids, int) else torrent_ids
    if not ids:
        return {"success": False, "error": "Aucun identifiant de torrent spécifié."}

    try:
        await transmission.call("torrent-start", {"ids": ids})
    except Exception as e:
        logger.error("Erreur lors du démarrage des torrents %s : %s", ids, e)
        return {"success": False, "error": f"Échec du démarrage des torrents : {e!s}"}

    logger.info("Torrents démarrés : %s", ids)
    return {"success": True, "message": f"Torrent(s) {ids} démarré(s) avec succès."}


@mcp.tool
async def transmission_remove_torrent(
    torrent_ids: list[int],
    delete_data: bool = True,
) -> dict[str, Any]:
    """Supprime un ou plusieurs torrents dans Transmission (avec suppression des données par défaut).

    Args:
        torrent_ids: Liste des identifiants (IDs) des torrents à supprimer (ex: [1] ou [1, 2]).
        delete_data: Si True (défaut), supprime également les fichiers téléchargés sur le disque. Si False, conserve les fichiers.

    Returns:
        Confirmation de la suppression ou message d'erreur.
    """
    ids = [torrent_ids] if isinstance(torrent_ids, int) else torrent_ids
    if not ids:
        return {"success": False, "error": "Aucun identifiant de torrent spécifié."}

    try:
        await transmission.call("torrent-remove", {"ids": ids, "delete-local-data": delete_data})
    except Exception as e:
        logger.error("Erreur lors de la suppression des torrents %s : %s", ids, e)
        return {"success": False, "error": f"Échec de la suppression des torrents : {e!s}"}

    action = "et leurs données ont été supprimés" if delete_data else "ont été retirés (données conservées)"
    logger.info("Torrents supprimés : %s (delete_data=%s)", ids, delete_data)
    return {"success": True, "message": f"Torrent(s) {ids} {action} avec succès."}


@mcp.tool
async def transmission_verify_torrent(torrent_ids: list[int]) -> dict[str, Any]:
    """Déclenche la vérification de l'intégrité des fichiers locaux (Verify Local Data) pour un ou plusieurs torrents.

    Args:
        torrent_ids: Liste des identifiants (IDs) des torrents à vérifier (ex: [1] ou [1, 2]).

    Returns:
        Confirmation du lancement de la vérification ou message d'erreur.
    """
    ids = [torrent_ids] if isinstance(torrent_ids, int) else torrent_ids
    if not ids:
        return {"success": False, "error": "Aucun identifiant de torrent spécifié."}

    try:
        await transmission.call("torrent-verify", {"ids": ids})
    except Exception as e:
        logger.error("Erreur lors du lancement de la vérification des torrents %s : %s", ids, e)
        return {"success": False, "error": f"Échec du lancement de la vérification : {e!s}"}

    logger.info("Vérification locale lancée pour les torrents : %s", ids)
    return {"success": True, "message": f"Vérification de l'intégrité locale lancée pour le(s) torrent(s) {ids}."}


@mcp.tool
async def transmission_set_location(
    torrent_ids: list[int],
    location: DownloadCategory,
    move: bool = True,
) -> dict[str, Any]:
    """Change l'emplacement de stockage des fichiers d'un ou plusieurs torrents.

    Args:
        torrent_ids: Liste des identifiants (IDs) des torrents concernés (ex: [1] ou [1, 2]).
        location: Répertoire de destination parmi : 'films', 'kids', 'series', 'musique'.
        move: Si True (défaut), déplace physiquement les fichiers téléchargés vers le nouvel emplacement.

    Returns:
        Confirmation du changement d'emplacement ou message d'erreur.
    """
    ids = [torrent_ids] if isinstance(torrent_ids, int) else torrent_ids
    if not ids:
        return {"success": False, "error": "Aucun identifiant de torrent spécifié."}

    try:
        resolved_path = resolve_download_dir(location)
    except ValueError as e:
        return {"success": False, "error": str(e)}

    try:
        await transmission.call("torrent-set-location", {"ids": ids, "location": resolved_path, "move": move})
    except Exception as e:
        logger.error("Erreur lors du déplacement des torrents %s vers '%s' : %s", ids, resolved_path, e)
        return {"success": False, "error": f"Échec du déplacement des fichiers : {e!s}"}

    logger.info("Emplacement des torrents %s changé vers '%s' (move=%s)", ids, resolved_path, move)
    return {
        "success": True,
        "message": f"Emplacement des torrents {ids} mis à jour vers '{resolved_path}' (déplacement physique : {move}).",
    }


@mcp.tool
async def transmission_add_torrent(
    torrent: str,
    download_dir: DownloadCategory | None = None,
) -> dict[str, Any]:
    """Ajoute et démarre un torrent dans Transmission depuis un fichier .torrent, un lien magnet ou une URL.

    Args:
        torrent: Chemin absolu vers un fichier .torrent local, lien magnet (magnet:?...) ou URL HTTP(S).
        download_dir: Répertoire de destination optionnel ('films', 'kids', 'series', 'musique').

    Returns:
        Détails du torrent ajouté (id, nom, hash) ou message d'erreur.
    """
    args: dict[str, Any] = {"paused": False}
    if download_dir:
        try:
            args["download-dir"] = resolve_download_dir(download_dir)
        except ValueError as e:
            return {"success": False, "error": str(e)}

    path = Path(torrent)
    if path.is_file():
        try:
            content = path.read_bytes()
            args["metainfo"] = base64.b64encode(content).decode("utf-8")
        except Exception as e:
            return {"success": False, "error": f"Erreur lors de la lecture du fichier torrent local : {e!s}"}
    else:
        args["filename"] = torrent

    try:
        res = await transmission.call("torrent-add", args)
    except Exception as e:
        logger.error("Erreur lors de l'ajout du torrent : %s", e)
        return {"success": False, "error": f"Transmission a rejeté l'ajout du torrent : {e!s}"}

    if "torrent-added" in res:
        info = res["torrent-added"]
        return {
            "success": True,
            "id": info.get("id"),
            "name": info.get("name"),
            "hash": info.get("hashString"),
            "destination": args.get("download-dir"),
            "message": f"Torrent '{info.get('name')}' (ID: {info.get('id')}) ajouté et démarré avec succès.",
        }
    elif "torrent-duplicate" in res:
        info = res["torrent-duplicate"]
        return {
            "success": True,
            "duplicate": True,
            "id": info.get("id"),
            "name": info.get("name"),
            "hash": info.get("hashString"),
            "destination": args.get("download-dir"),
            "message": f"Le torrent '{info.get('name')}' (ID: {info.get('id')}) est déjà présent dans Transmission.",
        }

    return {"success": True, "details": res}


if __name__ == "__main__":
    logger.info("Démarrage du serveur MCP Prowlarr/Transmission en Streamable HTTP sur %s:%d/mcp", HOST, PORT)
    mcp.run(transport="http", host=HOST, port=PORT, path="/mcp")
