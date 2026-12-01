# Darkma-AI-Terminal – Auswahl als Vorlage für das KI-Fenster von DarkCAD

Quelle: Export des Darkma-AI-Terminals aus DarkBot, Stand `main` `1d7602ef`, 01.12.2026.

Hier liegt nur die Auswahl, die DarkCAD übernimmt. Der vollständige Export liegt nicht im Repo, weil das Repo öffentlich ist. `INTEGRATION.md` beschreibt den ganzen Export und nennt deshalb auch Dateien, die hier fehlen.

Die Dateien sind unverändert und liegen am selben Pfad wie im DarkBot-Repo. Sie übersetzen für sich allein nicht. Sie sind Vorlage, kein Baustein. Wie DarkCAD sie übernimmt, steht im Plan, Abschnitt 5.5 und Phase 6.

## Was hier liegt

| Teil | Pfad unter `repo/` | Wofür in DarkCAD |
|---|---|---|
| Fenster | `frontend/src/features/bsc/ai/AiTab.tsx`, `AiPanels.tsx`, `DarkmaWindow.tsx`, `model.ts`, `model.test.ts`, `sniperAi.css`, `useAiStateRead.ts` | Oberfläche des KI-Fensters: Sitzungen, Verlauf, Eingabe, Anhänge mit Einfügen und Hineinziehen, Einstellungen |
| Knopf | `frontend/src/shared/ui/DarkmaButton.tsx`, `darkma.css`, `SecretField.tsx` | Knopf „✦ AI“ oben rechts |
| Ansteuerung von Claude Code | `bsc/ai-service/src/harness.rs`, `bsc/engine/crates/execution/src/ai/harness.rs` | Muster für Start, Sperren, Anmeldezustand, laufende Ausgabe, Bilder als Eingabe |
| Anhänge | `bsc/engine/crates/execution/src/ai/attachments.rs` | Muster für Prüfung und Ablage von Bildern und Texten |

## Was fehlt und warum

- Gateway, Betriebs-Skripte, `darkbotctl`, Key-Verwaltung, Kosten und Monatslimit, Optimizer, Training, Protobuf-Vertrag, Bauplan: gehören zu DarkBot und werden für DarkCAD nicht gebraucht.
- Der Reiter Optimization (`OptimizationTab.tsx`): gehört zu DarkBot.

## Was das Fenster von seinem Unterbau erwartet

Das Fenster rechnet nichts selbst. Es liest Zustand und sendet Befehle. DarkCAD ersetzt die DarkBot-Schichten dahinter durch einen kleinen Adapter mit denselben Aufgaben.

| Aufgabe | In der Vorlage | In DarkCAD |
|---|---|---|
| Sitzungen und Gruppen lesen | Abfrage `aiSessions` | ja |
| Verlauf einer Sitzung lesen | Abfrage `aiTranscript` | ja |
| Einstellungen lesen | Abfrage `aiSettings` | ja, ohne Keys |
| Nachricht senden, mit Anhängen | `bsc.ai.prompt` | ja |
| Antwort abbrechen | `bsc.ai.turn.stop` | ja |
| Anhang hinzufügen, entfernen | `bsc.ai.attachment.add`, `bsc.ai.attachment.remove` | ja |
| Sitzung ändern, Gruppe anlegen | `bsc.ai.session.set`, `bsc.ai.group.create` | ja |
| Modell, Effort, Thinking setzen | `bsc.ai.settings.set` | ja |
| An- und Abmelden | `bsc.ai.login`, `bsc.ai.logout` | ja, startet nur die Anmeldung von Claude Code |
| Freigaben beantworten | Abfrage `aiApprovals`, `bsc.ai.approval.reply` | nein |
| API-Keys und Anbieter-Test | `bsc.ai.key.*`, `bsc.ai.provider.test` | nein, zunächst |
