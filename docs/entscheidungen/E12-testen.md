# E12 – Wo getestet wird

**Entschieden am 02.12.2026.**

Der Schwerpunkt liegt auf dem Programm, nicht auf den Tests. Vollständig getestet wird auf dem Mac des Benutzers, nicht bei GitHub.

- GitHub prüft nur das Nötigste: Stil, Typen, Bau und die schnellen Tests, auf Linux.
- Alle übrigen Tests laufen auf dem Mac mit einem Befehl: `checks/alles-testen.sh`.
- Neue Tests entstehen nur noch, wo sie wenig kosten oder ein Fehler teuer wäre.
- Das Windows-Programm wird in Phase 8 auf dem Windows-Rechner übersetzt und geprüft.

Einzelheiten: Plan, Abschnitt 3 (E12) und 7.
