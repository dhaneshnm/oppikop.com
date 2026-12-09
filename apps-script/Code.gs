/**
 * Oppikop landing page form: saves each answer as one row in this spreadsheet.
 *
 * Paste this into Extensions > Apps Script inside your User Research Evidence Log,
 * then deploy it as a web app (Execute as: Me, Who has access: Anyone).
 * Answers go to a tab named "Landing page answers". The tab is created on the
 * first answer, so none of your existing tabs or columns change.
 */
const SHEET_NAME = 'Landing page answers';
const NOTIFY = true; // email yourself each time someone answers; set to false to turn off

// If you deployed the Dec 5 version and its "Landing page answers" tab already exists,
// rename or delete that tab first. That version had no "Hours a week" column.
const HEADERS = [
  'Received', 'Name', 'Email', 'Wants to learn', 'Hours a week', 'Already tried', 'Source',
  'Project', 'Unavoidable', 'Looked', 'Lacking', 'PULL score', 'Replied on', 'Notes'
];
// Added 2026-12-08, one column per form question. They go after the last column, never in the middle,
// so rows already in the sheet do not shift. On a tab that lacks any of these headers the script adds
// it the first time an answer arrives. A tab made before that date still has "Wants to learn, and why now"
// as its fourth header, which is right for the old rows. Rename that cell by hand if you want.
const ADDED = ['Why now', 'Got in the way', 'Suggested price'];

function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.website) return reply_({ ok: true }); // hidden field that only bots fill in

  const email = clean_(p.email, 254);
  const goal = clean_(p.goal, 4000);
  if (!email || !goal) return reply_({ ok: false, error: 'missing' });

  const name = clean_(p.name, 200);
  const hours = clean_(p.hours, 50);
  const tried = clean_(p.tried, 4000);
  const whyNow = clean_(p.why_now, 4000);
  const blocker = clean_(p.blocker, 4000);
  const budget = clean_(p.budget, 100);
  const source = clean_(p.source, 100);

  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    let sheet = ss.getSheetByName(SHEET_NAME);
    if (!sheet) {
      sheet = ss.insertSheet(SHEET_NAME);
      sheet.appendRow(HEADERS.concat(ADDED));
      sheet.setFrozenRows(1);
    }
    const row = [new Date(), name, email, goal, hours, tried, source];
    const added = [whyNow, blocker, budget];
    addedColumns_(sheet).forEach(function (column, i) {
      while (row.length < column) row.push('');
      row[column - 1] = added[i];
    });
    sheet.appendRow(row);
  } finally {
    lock.releaseLock();
  }

  if (NOTIFY) {
    MailApp.sendEmail(
      Session.getEffectiveUser().getEmail(),
      'New Oppikop answer from ' + (name || email),
      'Wants to learn: ' + goal +
      '\n\nWhy now: ' + (whyNow || '(blank)') +
      '\n\nAlready tried: ' + (tried || '(blank)') +
      '\n\nGot in the way: ' + (blocker || '(blank)') +
      '\n\nHours a week: ' + (hours || '(blank)') +
      '\n\nSuggested price: ' + (budget || '(blank)') +
      '\n\nEmail: ' + email +
      '\nSource: ' + source +
      '\n\n' + SpreadsheetApp.getActiveSpreadsheet().getUrl()
    );
  }
  return reply_({ ok: true });
}

// Finds the column of each ADDED header (1 is column A), in the order of ADDED.
// A header the tab does not have yet is added after its last column.
function addedColumns_(sheet) {
  let last = Math.max(sheet.getLastColumn(), 1);
  const head = sheet.getRange(1, 1, 1, last).getValues()[0];
  last = Math.max(last, HEADERS.length);
  return ADDED.map(function (header) {
    const found = head.indexOf(header);
    if (found >= 0) return found + 1;
    last += 1;
    sheet.getRange(1, last).setValue(header);
    return last;
  });
}

// Trims, caps the length, and stops a typed formula (=, +, -, @) from running in the sheet.
function clean_(value, max) {
  let s = String(value == null ? '' : value).trim().slice(0, max);
  if (/^[=+\-@]/.test(s)) s = "'" + s;
  return s;
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
