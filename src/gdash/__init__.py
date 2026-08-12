"""gdash — privates Garmin-Trainingsdashboard.

Drei Einstiegspunkte, die sich denselben Kern teilen:

* ``gdash.build``      baut aus dem lokalen Cache eine einzelne HTML-Datei
* ``gdash.watch``      pollt Garmin und baut neu, sobald eine Aktivität landet
* ``gdash.mcp_server`` stellt dieselben abgeleiteten Metriken als MCP-Tools bereit
"""

__version__ = "0.1.0"
