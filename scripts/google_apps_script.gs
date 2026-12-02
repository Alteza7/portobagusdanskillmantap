/**
 * Google Apps Script Web App untuk sinkronisasi 2-arah portobagusdanskillmantap <-> Google Sheets.
 *
 * Cara Pasang (1 menit):
 * 1. Buka Google Spreadsheet:
 *    https://docs.google.com/spreadsheets/d/1VJY2eZPfEQJQI2cIZTFN4dQMgBniGU0AEElmilG0v_o/edit
 * 2. Menu: Extensions -> Apps Script
 * 3. Hapus kode default, tempel seluruh kode file ini, lalu Save.
 * 4. Klik Deploy -> New deployment -> Type: Web app
 *    - Execute as: Me
 *    - Who has access: Anyone
 * 5. Salin Web App URL lalu tempel ke GOOGLE_APPS_SCRIPT_URL di file .env.
 */

var TABS = ["courses", "projects", "deadlines", "checklist", "portfolio"];

function doGet(e) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var out = {};
  TABS.forEach(function (name) {
    var sheet = ss.getSheetByName(name);
    if (!sheet || sheet.getLastRow() < 2) {
      out[name] = [];
      return;
    }
    var values = sheet.getDataRange().getValues();
    var headers = values[0];
    var rows = [];
    var tz = ss.getSpreadsheetTimeZone();
    for (var i = 1; i < values.length; i++) {
      var obj = {};
      for (var j = 0; j < headers.length; j++) {
        var val = values[i][j];
        if (val instanceof Date) {
          val = Utilities.formatDate(val, tz, "yyyy-MM-dd");
        }
        obj[headers[j]] = val;
      }
      rows.push(obj);
    }
    out[name] = rows;
  });
  return ContentService
    .createTextOutput(JSON.stringify(out))
    .setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  var payload = JSON.parse(e.postData.contents || "{}");
  var data = payload.data || {};
  var ss = SpreadsheetApp.getActiveSpreadsheet();

  TABS.forEach(function (name) {
    var rows = data[name] || [];
    var sheet = ss.getSheetByName(name) || ss.insertSheet(name);
    sheet.clearContents();
    if (!rows.length) return;
    var headers = Object.keys(rows[0]);
    var matrix = [headers];
    rows.forEach(function (r) {
      matrix.push(headers.map(function (h) {
        var v = r[h];
        if (v === undefined || v === null) return "";
        if (typeof v === "number" || typeof v === "boolean") return v;
        return String(v);
      }));
    });
    sheet.getRange(1, 1, matrix.length, headers.length).setValues(matrix);
  });

  return ContentService
    .createTextOutput(JSON.stringify({ ok: true }))
    .setMimeType(ContentService.MimeType.JSON);
}
