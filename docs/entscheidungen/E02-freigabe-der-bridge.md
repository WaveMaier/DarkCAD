# E2 – Freigabe in der Bridge

**Entschieden am 01.12.2026.**

Beide Prüfungen der Robust MCP Bridge sind aus („Review supported MCP Python requests in FreeCAD“ und „Review supported MCP file operations in FreeCAD“). FreeCAD fragt bei keinem Aufruf nach. Die beiden Haken nimmt der Benutzer einmal selbst heraus. DarkCAD ändert die Einstellungen der Bridge nicht, prüft sie aber bei jedem Verbinden.

Folge: Python der KI läuft ohne Rückfrage mit den Rechten des Benutzers. Die Sicherung liegt deshalb bei DarkCAD: Erlaubnisliste, Nachprüfung nach jedem Python-Aufruf, Wortlaut in der Historie.

Einzelheiten: Plan, Abschnitt 3 (E2), 5.1, 5.2 und 9.
