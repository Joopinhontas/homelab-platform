"""The apps that you may add or leave out.

The name of a tool is also its compose profile: the ones that are turned on are
listed in COMPOSE_PROFILES, in .env.
"""

INCLUDED = ("bazarr", "recyclarr", "unpackerr", "flaresolverr", "keeper")
TOOLS = INCLUDED


def chosen(text):
    """The tools of a COMPOSE_PROFILES line, or of what the page sent."""
    names = text.replace(",", " ").split() if isinstance(text, str) else text
    if not isinstance(names, (list, tuple, set)):
        raise ValueError("tools")
    unknown = [name for name in names if name not in TOOLS]
    if unknown:
        raise ValueError(str(unknown[0])[:40])
    return [name for name in TOOLS if name in names]
