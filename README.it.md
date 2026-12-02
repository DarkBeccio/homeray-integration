# Integrazione Homeray

**I controlli che la dashboard non può fare da sola.** Una piccola integrazione gratuita per Home Assistant che lavora insieme alle [card Homeray](https://github.com/DarkBeccio/homeray-cards). Legge solo i dati di Home Assistant: non invia nulla ai dispositivi né a internet.

🇬🇧 [Read in English](README.md)

## Cosa aggiunge

| | Cosa fa |
| --- | --- |
| **Dispositivi muti** | Trova i dispositivi che risultano disponibili ma non mandano nulla da ore. È così che di solito muore un dispositivo a batteria: resta fermo sull'ultimo valore (spesso "80 %") e non diventa mai non disponibile, quindi la dashboard Manutenzione di Home Assistant non lo vede. |
| **Il ritmo di ogni dispositivo** | Impara dallo storico degli ultimi 7 giorni ogni quanto trasmette ciascun dispositivo. Un sensore che parla ogni pochi minuti viene segnalato dopo un paio d'ore; uno che trasmette due volte al giorno resta tranquillo finché non è davvero in ritardo. Nessun elenco da scrivere, meno falsi allarmi. |
| **Tutte le batterie** | Sensori in percentuale, sensori binari "scarica" e sensori basso/medio/alto, una riga per dispositivo. Elenca anche il sensore di batteria che ha smesso di rispondere mentre il resto del dispositivo funziona. Telefoni e batterie di accumulo sono esclusi, perché per loro un livello basso è normale. |
| **Notifiche** | Genera un evento quando un problema inizia e quando finisce, con un messaggio già pronto in italiano o in inglese. Due blueprint lo trasformano in notifiche sul telefono e in un resoconto settimanale. |
| **Silenzia** | Metti a tacere un dispositivo per un'ora, un giorno, una settimana o finché non torna a posto, dalla card dei problemi di Homeray. Nel frattempo esce dagli elenchi, dai sensori e dalle notifiche. |
| **La rete di casa** | Riconosce tra i tuoi dispositivi router, switch, access point, powerline e server, con il piano e la stanza che hai dato loro in Home Assistant e il sensore Ping che li controlla. La mappa di Homeray Pro lo usa per disegnare la rete senza configurazione. |

### Rispetto alla dashboard Manutenzione di Home Assistant

| | Manutenzione | Homeray |
| --- | --- | --- |
| Dispositivi non disponibili e batterie scariche | ✓ | ✓ |
| Dispositivi morti senza diventare non disponibili | | ✓ |
| Sensori di batteria basso/medio/alto | | ✓ |
| Ignora telefoni e batterie di accumulo | | ✓ |
| Ignora singoli dispositivi (etichetta) | | ✓ |
| Soglie imparate per ogni dispositivo | | ✓ |
| Silenziare un dispositivo per un po' | | ✓ |
| Notifiche quando un problema inizia e finisce | | ✓ |
| Resoconto settimanale | | ✓ |
| Sensori da usare in automazioni e notifiche | | ✓ |

## Installazione

**Con HACS (consigliato):**

1. HACS → cerca **Homeray** (tipo Integrazione) → **Scarica**, poi riavvia Home Assistant.
2. Impostazioni → Dispositivi e servizi → **Aggiungi integrazione** → **Homeray**.

**Home Assistant 2026.11 o successivo (Marketplace):**

1. Impostazioni → **Marketplace** → **Aggiungi dal collegamento** (in alto a destra) → `https://github.com/DarkBeccio/homeray-integration` → Aggiungi.
2. Cerca **Homeray** (tipo Integrazione) → **Installa**. La configurazione si apre da sola; dopo gli aggiornamenti può servire un riavvio.

**Se Homeray non compare nella ricerca di HACS** (repository personalizzato):

1. HACS → tre puntini (in alto a destra) → **Repository personalizzati** → `https://github.com/DarkBeccio/homeray-integration`, tipo **Integrazione**.
2. Cerca **Homeray** in HACS, **Scarica**, poi riavvia Home Assistant.
3. Impostazioni → Dispositivi e servizi → **Aggiungi integrazione** → **Homeray**.

Serve Home Assistant 2026.1 o successivo.

## Opzioni

Impostazioni → Dispositivi e servizi → Homeray → **Configura**.

| Opzione | Predefinito | Cosa fa |
| --- | --- | --- |
| Muto dopo (ore) | 24 | Per quanto un dispositivo può non mandare nulla prima di essere elencato come muto |
| Impara ogni quanto trasmette ciascun dispositivo | Sì | Muto dopo 1,5 volte il silenzio più lungo degli ultimi 7 giorni (da 2 ore a 7 giorni). Serve il recorder |
| Dispositivi da controllare | Solo a batteria | Oppure tutti i dispositivi con sensori |
| Batteria scarica sotto (%) | 20 | Soglia per i sensori in percentuale |
| Ignora le batterie ricaricabili | Sì | Esclude telefoni e dispositivi con un sensore di ricarica o di accumulo |
| Etichetta dei dispositivi da ignorare | `fuori_monitoraggio` | La stessa etichetta usata dalla card dei problemi |

Un riavvio fa ripartire il conteggio: Home Assistant non conserva l'ora dell'ultimo messaggio tra un riavvio e l'altro, quindi subito dopo un riavvio nessun dispositivo può risultare muto. L'attributo `ready` dice quando il controllo è attivo.

## Sensori

| Entità | Stato | Attributi |
| --- | --- | --- |
| `sensor.homeray_problems` | Problemi aperti: dispositivi che non rispondono, dispositivi muti, batterie scariche, integrazioni ferme (non gli aggiornamenti, non i dispositivi silenziati) | `unavailable`, `silent`, `battery`, `integration`, `snoozed`, `problems` (tipo, nome) |
| `sensor.homeray_silent_devices` | Numero di dispositivi muti | `devices` (nome, device_id, ore), `silent_after_hours`, `ready` |
| `sensor.homeray_low_batteries` | Numero di batterie scariche | `batteries` (nome, entity_id, tipo, livello) |

## Notifiche

**Notifiche sul telefono** (serve l'app Companion): un messaggio quando un dispositivo smette di rispondere, diventa muto, ha la batteria scarica o un'integrazione si ferma, e se vuoi anche quando torna a posto ("Lampada risponde di nuovo (dopo 25 min)").

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDarkBeccio%2Fhomeray-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomeray%2Fproblem_notification.yaml)

**Resoconto settimanale**: una volta alla settimana, cosa è successo ("Homeray, ultimi 7 giorni: 3 cadute, 1 batteria scarica. Più problemi: Presa giardino (2). Il più lungo: Presa giardino, 4 ore.").

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDarkBeccio%2Fhomeray-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomeray%2Fweekly_report.yaml)

Per costruire automazioni tue:

| | Dati |
| --- | --- |
| Evento `homeray_problem` | `kind` (`unavailable`, `silent`, `battery`, `integration`), `device_id` o `entry_id`, `name`, `area`, `title`, `message` |
| Evento `homeray_resolved` | Gli stessi, più `duration` in secondi |
| Azione `homeray.report` | Restituisce il riepilogo degli ultimi `days` giorni (7 se non indicato): conteggi per tipo, dispositivi con più problemi, caduta più lunga, problemi aperti e `message` |

I problemi già aperti all'avvio di Home Assistant non mandano di nuovo la notifica. I dispositivi silenziati non mandano nulla.

## Mappa di rete

Per i dispositivi che Homeray non riconosce, o per correggerlo, dai al dispositivo un'etichetta: `homeray_router`, `homeray_switch`, `homeray_ap`, `homeray_powerline`, `homeray_powerline_wifi`, `homeray_server` o `homeray_alarm`. `homeray_hide` lo esclude. Piani e stanze vengono da Home Assistant (Impostazioni → Aree, etichette e zone).

Riconosciuti oggi: FRITZ!, UniFi, TP-Link Omada, devolo, ASUS, Netgear, MikroTik, OpenWrt, Keenetic, Huawei LTE, Vodafone Station, Freebox, SFR Box, router UPnP, Synology, QNAP, TrueNAS, Proxmox e l'host di Home Assistant.

## Per chi sviluppa card

Comandi WebSocket, solo per gli amministratori: `homeray/status` (dispositivi muti, batterie, dispositivi non disponibili, integrazioni ferme, silenziati, opzioni), `homeray/network` (piani e apparati di rete), `homeray/log` (problemi degli ultimi `days` giorni, problemi aperti, riepilogo), `homeray/snooze` (`device_id`, `hours` facoltativo; senza ore finché il dispositivo non torna a posto) e `homeray/unsnooze` (`device_id`). Homeray è pensato per chi gestisce la domotica; gli altri utenti ricevono l'errore `unauthorized`.

## Assistenza

Problemi e idee: [GitHub issues](https://github.com/DarkBeccio/homeray-integration/issues) o support@homeray.app. Se Homeray ti è utile, puoi [offrirmi un caffè](https://paypal.me/AndreaGuarducci1992).

Licenza MIT © 2026 DarkBeccio
