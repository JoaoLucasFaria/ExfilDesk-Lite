"""Known community editions with their original publication pages."""

from app.services.map_images import MapEdition

AUTHOR = "RE3MR"
SITE = "https://reemr.se/"
LICENSE = "https://creativecommons.org/licenses/by-nc-sa/4.0/"


def _external(slug, *editions):
    return tuple(
        MapEdition(title.lower().replace(" ", "-"), title, AUTHOR, f"{SITE}{slug}/", license_url=LICENSE)
        for title in editions
    )


MAPS = {
    "Customs": _external("customs", "Customs", "Dorms (3D)"),
    "Woods": _external("woods", "Woods", "Woods (clean)", "Train Depot"),
    "Shoreline": _external("shoreline", "Shoreline", "Resort"),
    "Reserve": _external("reserve", "Reserve", "Tunnels (3D)"),
    "Interchange": _external("interchange", "Interchange", "Mall interior"),
    "Factory": _external("factory", "Factory"),
    "Lighthouse": _external("lighthouse", "Vertical", "Horizontal"),
    "Streets of Tarkov": _external("streetsoftarkov", "Streets of Tarkov", "Cache map", "Lexos minefield"),
    "The Lab": (
        MapEdition("reference", "The Lab", "The Tarkov Handbook",
                   "https://thetarkovhandbook.com/Labs.html",
                   note="No confirmed static 3D map. The source provides a 2D reference."),
    ),
    "Ground Zero": _external("ground-zero", "Ground Zero"),
    "Labyrinth": _external("labyrinth", "Labyrinth"),
    "Icebreaker": _external("icebreaker", "Icebreaker"),
    "Terminal": (
        MapEdition("reference", "Terminal", AUTHOR, f"{SITE}terminal/",
                   note="No confirmed static 3D map. The source provides a 2D reference."),
    ),
}
