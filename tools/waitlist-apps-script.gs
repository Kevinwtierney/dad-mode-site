/**
 * Dad Mode waitlist: saves sign-ups from the website into this Google Sheet.
 *
 * Setup (once):
 * 1. Create a Google Sheet named "Dad Mode waitlist".
 * 2. Extensions > Apps Script. Delete the sample code and paste this whole file. Save.
 * 3. Deploy > New deployment > type "Web app".
 *    Execute as: Me.  Who has access: Anyone.  Click Deploy and allow access.
 * 4. Copy the Web app URL (ends in /exec) into assets/config.js as waitlistScriptUrl.
 *
 * After editing this script, use Deploy > Manage deployments > Edit > Version: New version,
 * so the same URL keeps working.
 */

var MAX_LEN = 254;
var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function doPost(e) {
  var p = (e && e.parameter) || {};
  var email = String(p.email || "").trim().toLowerCase();
  var source = String(p.source || "site").slice(0, 20);

  if (p.company) return reply_("ok");                       // bot filled the hidden field
  if (!EMAIL_RE.test(email) || email.length > MAX_LEN) return reply_("invalid");

  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
    if (sheet.getLastRow() === 0) sheet.appendRow(["email", "signed up", "source"]);

    var last = sheet.getLastRow();
    if (last > 1) {
      var existing = sheet.getRange(2, 1, last - 1, 1).getValues();
      for (var i = 0; i < existing.length; i++) {
        if (existing[i][0] === email) return reply_("ok");    // already on the list
      }
    }
    // Prefix guards against a value being read as a formula.
    sheet.appendRow([email.replace(/^[=+\-@]/, "'$&"), new Date(), source]);
    return reply_("ok");
  } finally {
    lock.releaseLock();
  }
}

function doGet() {
  return reply_("Dad Mode waitlist endpoint. Use the form on the website.");
}

function reply_(status) {
  return ContentService.createTextOutput(JSON.stringify({ status: status }))
    .setMimeType(ContentService.MimeType.JSON);
}
