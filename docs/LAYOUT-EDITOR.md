# Frame layout editor

Requires the optional UMMA Frame Art integration (version 1.5.0+) and an HA administrator account. The standalone `umma/` package remains independently installable without the editor or TV integrations.

After installing the entire `custom_components/frame_energy` folder and restarting Home Assistant, open **Frame Layout** in the sidebar (path `/umma-frame-editor`). No extra account, token, browser extension or frontend card is needed.

1. Choose a saved picture or **Add picture** (JPEG/PNG, up to 12 MB and 40 megapixels). Pictures are resized in the browser before sending over HA’s authenticated connection, then validated again on the server. They are centre-cropped to 1920 × 1080, with EXIF orientation applied, as they will appear on the TV. New pictures inherit the currently selected picture's saved layout. Adding a picture does not make it active.
2. Drag the date, update time, prayer heading, next prayer/time, tomorrow's date, or each of the six forecast days. A forecast day's date/icon/temperatures/description move together. These are display elements, not arbitrary HA entity cards.
3. Select an item to change its position, text size, colour, visibility and text alignment. Use X/Y for precise placement; with the canvas focused, arrows move the selected item one pixel, Shift + arrows ten. Positions use the 1920 × 1080 canvas, regardless of browser size.
4. **Exact preview** generates the real JPEG using current HA prayer/weather data and the same Pillow renderer used by automatic updates. It does not save changes or send anything to the TV. The draggable editor labels and weather icons are approximate guides; use Exact preview for font metrics, icon appearance and edge clamping.
5. **Save & use this layout** persists that picture's layout and makes it active for subsequent scheduled updates. **Update TV now** is a separate, explicit action and only uploads while the TV is in Art Mode. Changing another picture's layout does not overwrite this one.
6. **Export layout** downloads a portable JSON of the positions/styles; **Import layout** applies one to the selected picture as unsaved edits. The picture itself is not embedded in exported JSON. Preview and save after importing.

The optional tomorrow-date label appears in the final image only when the next adhan is tomorrow. Forecast days with no data are not drawn; faint placeholders in the editor let you position those future slots. The editor's Show this item control overrides the legacy global update-time flag after layouts have been created.

## Persistence and backup

HA stores profiles, active selection and their layout in `/config/.storage/frame_energy.<entry_id>.layouts`. Uploaded background JPEGs live in `/config/frame_energy/backgrounds/`. Both belong in the encrypted, off-device HA backup. Exported layouts are useful additional copies but contain no picture or pairing credentials.

Up to 50 pictures are supported. The editor intentionally offers no permanent picture deletion. For the original picture, the existing configured background is retained; changing that older background setting later does not change an already saved editor profile. Add a new picture through the editor instead.

Editor reads and writes use Home Assistant's authenticated WebSocket API and require an administrator account. Only the JavaScript UI module is served as a static file; uploaded/private backgrounds are returned through the authenticated API. Image filenames are generated server-side. Layout coordinates, sizes, colours and uploads are validated before use.

## Updating and rollback

Back up the installed component before upgrading. Replace the whole component from this fork, validate HA configuration, then restart. A hard browser refresh may be needed after an editor update.

To roll back, restore the previous component folder from backup and restart HA. Saved layouts/pictures can remain untouched for a future re-upgrade. This change does not move or recreate any standalone UMMA source/template entities.
