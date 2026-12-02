# E4 – Technik

**Entschieden am 01.12.2026.**

DarkCAD ist nach der DarkBot-Architektur gebaut.

| Teil | Technik |
|---|---|
| Oberfläche | React und TypeScript, mit Echtzeitschicht und Graphite-Bausteinen aus dem Kit |
| Gateway | Rust, aus dem Kit, ohne DarkBot-Teile |
| Vertrag | Protobuf, Paket `darkcad/v1` |
| Kern, Tür, Anschluss | Python |
| Fenster | Tauri 2 |

Alles Python steckt in einem Programm `darkcad`, das die App mitbringt, samt dem Server der Bridge in fester Version (0.8.0).

Einzelheiten: Plan, Abschnitt 3 (E4) und 4.
