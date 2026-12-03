/**
 * Google Apps Script — Exam Generator & OMR Analyzer Dashboard
 *
 * CARA INISIALISASI AWAL (CUKUP JALANKAN 1 KALI):
 * Pilih fungsi `setup` pada menu dropdown di atas editor Apps Script, lalu klik tombol "Run".
 * Fungsi `setup()` otomatis membuat 3 sheet baku:
 *   1. "Dashboard"        -> Ringkasan akumulasi per Question Code, status Review (>=3x), & silsilah kode soal
 *   2. "Raw_Analysis_Log" -> Log riwayat setiap kemunculan soal per tanggal ujian (Date of Exam)
 *   3. "Review_History"   -> Catatan review Manager Exam & relasi Parent Question Code -> New Question Code
 */

var DASHBOARD_SHEET_NAME = "Dashboard";
var LOG_SHEET_NAME = "Raw_Analysis_Log";
var REVIEW_SHEET_NAME = "Review_History";

var SHORT_MONTH_NAMES = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
];

var LOG_HEADERS = [
  "Date of Exam",
  "Course Title",
  "Exam Name",
  "Question Code",
  "ATA",
  "Answer Key",
  "Correct A",
  "Participants A",
  "Rate A (%)",
  "Correct B",
  "Participants B",
  "Rate B (%)",
  "Total Correct",
  "Total Participants",
  "Combined Rate (%)",
  "Status"
];

var DASHBOARD_HEADERS = [
  "Question Code",
  "ATA",
  "Answer Key",
  "Times Appeared",
  "Cumulative Rate (%)",
  "Status",
  "Date of Exam",
  "Parent Code",
  "Replaced By"
];

var REVIEW_HEADERS = [
  "Review Date",
  "Parent Question Code",
  "New Question Code",
  "ATA",
  "Times Appeared",
  "Last Rate (%)",
  "Review Note"
];

/**
 * Mengubah Date object atau string tanggal menjadi format bulan singkat "DD MMM YYYY" (contoh: "24 Nov 2026").
 */
function formatDateDDMMMYYYY_(val) {
  if (!val) {
    var now = new Date();
    return ("0" + now.getDate()).slice(-2) + " " + SHORT_MONTH_NAMES[now.getMonth()] + " " + now.getFullYear();
  }

  if (Object.prototype.toString.call(val) === "[object Date]" && !isNaN(val.getTime())) {
    return ("0" + val.getDate()).slice(-2) + " " + SHORT_MONTH_NAMES[val.getMonth()] + " " + val.getFullYear();
  }

  var str = String(val).trim();
  if (/^\d{2}\s+[A-Za-z]{3}\s+\d{4}$/.test(str)) {
    return str;
  }

  var parsed = new Date(str);
  if (!isNaN(parsed.getTime())) {
    return ("0" + parsed.getDate()).slice(-2) + " " + SHORT_MONTH_NAMES[parsed.getMonth()] + " " + parsed.getFullYear();
  }
  return str;
}

/**
 * Jalankan fungsi ini SATU KALI di awal melalui tombol Run di Google Apps Script.
 * Aman dijalankan ulang (idempotent): tidak akan menghapus baris data yang sudah ada.
 */
function setup() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();

  var dashSheet = ensureDashboardSheet_(ss);
  var logSheet = ensureLogSheet_(ss);
  var reviewSheet = ensureReviewSheet_(ss);

  // Urutkan posisi tab: 1. Dashboard, 2. Raw_Analysis_Log, 3. Review_History
  ss.setActiveSheet(dashSheet);
  ss.moveActiveSheet(1);
  ss.setActiveSheet(logSheet);
  ss.moveActiveSheet(2);
  ss.setActiveSheet(reviewSheet);
  ss.moveActiveSheet(3);
  ss.setActiveSheet(dashSheet);

  if (logSheet.getLastRow() >= 2) {
    rebuildDashboard();
  }

  Logger.log(
    "Setup completed! Sheets '" +
      DASHBOARD_SHEET_NAME + "', '" +
      LOG_SHEET_NAME + "', and '" +
      REVIEW_SHEET_NAME + "' are ready."
  );
}

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu("Exam Dashboard")
    .addItem("1. Initialize Sheets & Columns (setup)", "setup")
    .addSeparator()
    .addItem("2. Rebuild Dashboard Now", "rebuildDashboard")
    .addToUi();
}

function doGet(e) {
  var wantJson = e && e.parameter && String(e.parameter.format || "").toLowerCase() === "json";
  if (wantJson) {
    return ContentService.createTextOutput(
      JSON.stringify(getDashboardData())
    ).setMimeType(ContentService.MimeType.JSON);
  }

  try {
    return HtmlService.createHtmlOutputFromFile("index")
      .setTitle("Exam Question Bank — Analysis Dashboard")
      .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
  } catch (err) {
    return ContentService.createTextOutput(
      JSON.stringify(getDashboardData())
    ).setMimeType(ContentService.MimeType.JSON);
  }
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);

  try {
    if (!e || !e.postData || !e.postData.contents) {
      throw new Error("Empty request payload.");
    }

    var payload = JSON.parse(e.postData.contents);

    // Mendukung penyimpanan hasil Review Manager langsung dari index.html
    if (payload.action === "submit_review") {
      var updatedDashboard = submitQuestionReview(payload);
      return ContentService.createTextOutput(
        JSON.stringify(updatedDashboard)
      ).setMimeType(ContentService.MimeType.JSON);
    }

    var items = payload.questions || [];
    if (!items.length) {
      throw new Error("No question analysis items found in payload.");
    }

    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var logSheet = ensureLogSheet_(ss);
    ensureReviewSheet_(ss);

    var examDateStr = formatDateDDMMMYYYY_(payload.date_of_exam || payload.uploaded_at);
    var courseTitle = String(payload.course_title || "-").trim();
    var courseName = String(payload.course_name || "-").trim();

    var newRows = [];
    for (var i = 0; i < items.length; i++) {
      var q = items[i];
      var totalRate = Number(q.total_rate || 0);
      var status = (totalRate > 90 || totalRate < 50) ? "Review Question" : "Normal";

      newRows.push([
        examDateStr,
        courseTitle,
        courseName,
        String(q.question_code || "").trim(),
        String(q.ata || "").trim(),
        String(q.correct_answer || "").trim(),
        Number(q.correct_count_a || 0),
        Number(q.total_participants_a || 0),
        q.rate_a !== null && q.rate_a !== undefined ? Number(q.rate_a) : "",
        Number(q.correct_count_b || 0),
        Number(q.total_participants_b || 0),
        q.rate_b !== null && q.rate_b !== undefined ? Number(q.rate_b) : "",
        Number(q.total_correct || 0),
        Number(q.total_participants || 0),
        totalRate,
        status
      ]);
    }

    var startRow = logSheet.getLastRow() + 1;
    var range = logSheet.getRange(startRow, 1, newRows.length, newRows[0].length);
    // Kunci format Plain Text (@) pada Date of Exam (kolom 1), Question Code (kolom 4), ATA (kolom 5), Answer Key (kolom 6)
    logSheet.getRange(startRow, 1, newRows.length, 1).setNumberFormat("@");
    logSheet.getRange(startRow, 4, newRows.length, 3).setNumberFormat("@");
    range.setValues(newRows);

    var dashboardSummary = rebuildDashboard();

    return ContentService.createTextOutput(
      JSON.stringify({
        status: "ok",
        appended_rows: newRows.length,
        unique_questions: dashboardSummary.uniqueQuestions,
        review_questions: dashboardSummary.reviewQuestions
      })
    ).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(
      JSON.stringify({
        status: "error",
        message: String(err && err.message ? err.message : err)
      })
    ).setMimeType(ContentService.MimeType.JSON);
  } finally {
    lock.releaseLock();
  }
}

/**
 * Menyimpan hasil review Manager Exam ke sheet Review_History, menghubungkan Parent -> New Question Code,
 * mengubah status menjadi "Reviewed", lalu mengembalikan data Dashboard terbaru.
 */
function submitQuestionReview(reviewInput) {
  if (!reviewInput || !reviewInput.question_code) {
    throw new Error("Question Code is required for review submission.");
  }

  var parentCode = String(reviewInput.question_code || "").trim();
  var newCode = String(reviewInput.new_question_code || "").trim();
  var note = String(reviewInput.review_note || "").trim();
  var reviewDateStr = formatDateDDMMMYYYY_(new Date());

  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var logSheet = ensureLogSheet_(ss);
  var reviewSheet = ensureReviewSheet_(ss);

  // Cari statistik terakhir dari soal yang di-review
  var ata = String(reviewInput.ata || "-").trim();
  var timesAppeared = Number(reviewInput.times_appeared || 0);
  var lastRate = Number(reviewInput.cumulative_rate || 0);

  if (logSheet.getLastRow() >= 2 && timesAppeared === 0) {
    var rawData = logSheet.getRange(2, 1, logSheet.getLastRow() - 1, LOG_HEADERS.length).getValues();
    var cnt = 0;
    var sum = 0;
    for (var i = 0; i < rawData.length; i++) {
      if (String(rawData[i][3] || "").trim() === parentCode) {
        cnt += 1;
        sum += Number(rawData[i][14] || 0);
        if (rawData[i][4]) ata = String(rawData[i][4]).trim();
      }
    }
    if (cnt > 0) {
      timesAppeared = cnt;
      lastRate = Math.round((sum / cnt) * 100) / 100;
    }
  }

  var nextRow = reviewSheet.getLastRow() + 1;
  reviewSheet.getRange(nextRow, 1, 1, 4).setNumberFormat("@");
  reviewSheet.getRange(nextRow, 6, 1, 1).setNumberFormat("0.00");
  reviewSheet.getRange(nextRow, 7, 1, 1).setNumberFormat("@");
  reviewSheet.getRange(nextRow, 1, 1, REVIEW_HEADERS.length).setValues([[
    reviewDateStr,
    parentCode,
    newCode || "-",
    ata,
    timesAppeared,
    lastRate,
    note || "-"
  ]]);

  rebuildDashboard();
  return getDashboardData();
}

function ensureLogSheet_(ss) {
  var sheet = ss.getSheetByName(LOG_SHEET_NAME);
  if (!sheet) {
    sheet = ss.insertSheet(LOG_SHEET_NAME);
  }

  sheet.getRange(1, 1, 1, sheet.getMaxColumns()).clear();
  sheet.getRange(1, 1, 1, LOG_HEADERS.length).setValues([LOG_HEADERS]);
  styleHeaderRange_(sheet.getRange(1, 1, 1, LOG_HEADERS.length));
  sheet.setFrozenRows(1);

  var maxRows = Math.max(sheet.getMaxRows() - 1, 1);
  sheet.getRange(2, 1, maxRows, 1).setNumberFormat("@");
  sheet.getRange(2, 4, maxRows, 3).setNumberFormat("@");

  var logWidths = [145, 190, 190, 160, 85, 95, 95, 115, 100, 95, 115, 100, 110, 130, 135, 140];
  for (var i = 0; i < logWidths.length; i++) {
    sheet.setColumnWidth(i + 1, logWidths[i]);
  }
  return sheet;
}

function ensureDashboardSheet_(ss) {
  var sheet = ss.getSheetByName(DASHBOARD_SHEET_NAME);
  if (!sheet) {
    sheet = ss.insertSheet(DASHBOARD_SHEET_NAME, 0);
  }

  sheet.getRange(1, 1, 1, sheet.getMaxColumns()).clear();
  sheet.getRange(1, 1, 1, DASHBOARD_HEADERS.length).setValues([DASHBOARD_HEADERS]);
  styleHeaderRange_(sheet.getRange(1, 1, 1, DASHBOARD_HEADERS.length));
  sheet.setFrozenRows(1);

  var maxRows = Math.max(sheet.getMaxRows() - 1, 1);
  sheet.getRange(2, 1, maxRows, 3).setNumberFormat("@");
  sheet.getRange(2, 7, maxRows, 3).setNumberFormat("@");

  var dashWidths = [175, 85, 100, 135, 160, 150, 145, 165, 165];
  for (var w = 0; w < dashWidths.length; w++) {
    sheet.setColumnWidth(w + 1, dashWidths[w]);
  }
  return sheet;
}

function ensureReviewSheet_(ss) {
  var sheet = ss.getSheetByName(REVIEW_SHEET_NAME);
  if (!sheet) {
    sheet = ss.insertSheet(REVIEW_SHEET_NAME);
  }

  sheet.getRange(1, 1, 1, sheet.getMaxColumns()).clear();
  sheet.getRange(1, 1, 1, REVIEW_HEADERS.length).setValues([REVIEW_HEADERS]);
  styleHeaderRange_(sheet.getRange(1, 1, 1, REVIEW_HEADERS.length));
  sheet.setFrozenRows(1);

  var maxRows = Math.max(sheet.getMaxRows() - 1, 1);
  sheet.getRange(2, 1, maxRows, 4).setNumberFormat("@");
  sheet.getRange(2, 7, maxRows, 1).setNumberFormat("@");

  var revWidths = [140, 180, 180, 85, 130, 125, 340];
  for (var r = 0; r < revWidths.length; r++) {
    sheet.setColumnWidth(r + 1, revWidths[r]);
  }
  return sheet;
}

function readReviewLineageMaps_(reviewSheet) {
  var byParent = {};
  var byChild = {};

  if (!reviewSheet || reviewSheet.getLastRow() < 2) {
    return { byParent: byParent, byChild: byChild };
  }

  var rows = reviewSheet.getRange(2, 1, reviewSheet.getLastRow() - 1, REVIEW_HEADERS.length).getValues();
  for (var i = 0; i < rows.length; i++) {
    var revDate = formatDateDDMMMYYYY_(rows[i][0]);
    var pCode = String(rows[i][1] || "").trim();
    var nCodeRaw = String(rows[i][2] || "").trim();
    var nCode = (nCodeRaw && nCodeRaw !== "-") ? nCodeRaw : "";
    var ata = String(rows[i][3] || "").trim();
    var prevCount = Number(rows[i][4] || 0);
    var prevRate = Number(rows[i][5] || 0);
    var note = String(rows[i][6] || "").trim();

    if (!pCode) continue;

    var info = {
      review_date: revDate,
      parent_code: pCode,
      new_question_code: nCode,
      ata: ata,
      times_appeared: prevCount,
      last_rate: prevRate,
      review_note: note
    };
    byParent[pCode] = info;
    if (nCode) {
      byChild[nCode] = info;
    }
  }

  return { byParent: byParent, byChild: byChild };
}

function aggregateRecords_(logSheet, reviewSheet) {
  var lineage = readReviewLineageMaps_(reviewSheet);
  var lastLogRow = logSheet.getLastRow();
  if (lastLogRow < 2) {
    return { records: [], totalLogRows: 0, examSessions: 0 };
  }

  var rawData = logSheet.getRange(2, 1, lastLogRow - 1, LOG_HEADERS.length).getValues();
  var map = {};
  var orderKeys = [];
  var sessionSet = {};

  for (var i = 0; i < rawData.length; i++) {
    var row = rawData[i];
    var qCode = String(row[3] || "").trim();
    if (!qCode) continue;

    var examDate = formatDateDDMMMYYYY_(row[0]);
    var cTitle = String(row[1] || "").trim();
    var eName = String(row[2] || "").trim();
    sessionSet[examDate + "|" + cTitle + "|" + eName] = true;

    var rateA = row[8] !== "" && row[8] !== null ? Number(row[8]) : null;
    var rateB = row[11] !== "" && row[11] !== null ? Number(row[11]) : null;
    var totalCorrect = Number(row[12] || 0);
    var totalPart = Number(row[13] || 0);
    var combinedRate = Number(row[14] || 0);

    if (!map[qCode]) {
      map[qCode] = {
        questionCode: qCode,
        ata: String(row[4] || "").trim(),
        answerKey: String(row[5] || "").trim(),
        count: 0,
        sumRate: 0.0,
        dateOfExam: examDate,
        history: []
      };
      orderKeys.push(qCode);
    }

    var entry = map[qCode];
    entry.count += 1;
    entry.sumRate += combinedRate;
    if (row[4]) entry.ata = String(row[4]).trim();
    if (row[5]) entry.answerKey = String(row[5]).trim();
    if (examDate) entry.dateOfExam = examDate;

    entry.history.push({
      appearance_no: entry.count,
      date_of_exam: examDate,
      course_title: cTitle,
      exam_name: eName,
      rate_a: rateA,
      rate_b: rateB,
      total_correct: totalCorrect,
      total_participants: totalPart,
      combined_rate: combinedRate
    });
  }

  var records = [];
  for (var k = 0; k < orderKeys.length; k++) {
    var item = map[orderKeys[k]];
    var avgRate = Math.round((item.sumRate / item.count) * 100) / 100;
    var revAsParent = lineage.byParent[item.questionCode] || null;
    var revAsChild = lineage.byChild[item.questionCode] || null;

    var isReviewed = Boolean(revAsParent);
    var meetsMinAppearances = item.count >= 3;
    var isEasy = !isReviewed && meetsMinAppearances && avgRate > 90;
    var isHard = !isReviewed && meetsMinAppearances && avgRate < 50;
    var isReviewRequired = isEasy || isHard;

    var statusLabel = "Normal";
    var highlightType = "normal";
    var sortPriority = 1;

    if (isReviewed) {
      statusLabel = "Reviewed";
      highlightType = "reviewed";
      sortPriority = 2;
    } else if (isReviewRequired) {
      statusLabel = "Review Question";
      highlightType = isHard ? "hard" : "easy";
      sortPriority = 0;
    }

    records.push({
      question_code: item.questionCode,
      ata: item.ata,
      answer_key: item.answerKey,
      times_appeared: item.count,
      cumulative_rate: avgRate,
      status: statusLabel,
      highlight_type: highlightType,
      priority: sortPriority,
      date_of_exam: item.dateOfExam,
      parent_code: revAsChild ? revAsChild.parent_code : "",
      parent_review_note: revAsChild ? revAsChild.review_note : "",
      parent_review_date: revAsChild ? revAsChild.review_date : "",
      parent_last_rate: revAsChild ? revAsChild.last_rate : null,
      replaced_by: revAsParent ? revAsParent.new_question_code : "",
      review_note: revAsParent ? revAsParent.review_note : "",
      review_date: revAsParent ? revAsParent.review_date : "",
      history: item.history
    });
  }

  // Sort: 0 = Review Question (>=3x & <50%/>90%) paling atas, 1 = Normal, 2 = Reviewed
  records.sort(function(a, b) {
    if (a.priority !== b.priority) {
      return a.priority - b.priority;
    }
    if (a.priority === 0) {
      var aHard = a.highlight_type === "hard";
      var bHard = b.highlight_type === "hard";
      if (aHard !== bHard) {
        return aHard ? -1 : 1;
      }
      return aHard ? (a.cumulative_rate - b.cumulative_rate) : (b.cumulative_rate - a.cumulative_rate);
    }
    return a.question_code.localeCompare(b.question_code);
  });

  return {
    records: records,
    totalLogRows: rawData.length,
    examSessions: Object.keys(sessionSet).length
  };
}

function rebuildDashboard() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var logSheet = ensureLogSheet_(ss);
  var reviewSheet = ensureReviewSheet_(ss);
  var dashSheet = ensureDashboardSheet_(ss);

  if (dashSheet.getFilter()) {
    dashSheet.getFilter().remove();
  }
  dashSheet.clear();

  dashSheet.getRange(1, 1, 1, DASHBOARD_HEADERS.length).setValues([DASHBOARD_HEADERS]);
  styleHeaderRange_(dashSheet.getRange(1, 1, 1, DASHBOARD_HEADERS.length));
  dashSheet.setFrozenRows(1);

  var agg = aggregateRecords_(logSheet, reviewSheet);
  var records = agg.records;
  var reviewCount = 0;

  var outRows = [];
  var bgColors = [];

  for (var r = 0; r < records.length; r++) {
    var rec = records[r];
    if (rec.status === "Review Question") {
      reviewCount += 1;
    }

    outRows.push([
      rec.question_code,
      rec.ata,
      rec.answer_key,
      rec.times_appeared,
      rec.cumulative_rate,
      rec.status,
      rec.date_of_exam,
      rec.parent_code || "-",
      rec.replaced_by || "-"
    ]);

    var rowColor = (r % 2 === 1) ? "#F9FAFB" : "#FFFFFF";
    if (rec.highlight_type === "easy") {
      rowColor = "#D4EDDA"; // Green (>=3x & >90%)
    } else if (rec.highlight_type === "hard") {
      rowColor = "#F8D7DA"; // Light Red (>=3x & <50%)
    } else if (rec.highlight_type === "reviewed") {
      rowColor = "#EFF6FF"; // Soft Blue (Reviewed)
    }

    var colorRow = [];
    for (var c = 0; c < DASHBOARD_HEADERS.length; c++) {
      colorRow.push(rowColor);
    }
    bgColors.push(colorRow);
  }

  if (outRows.length > 0) {
    dashSheet.getRange(2, 1, outRows.length, 3).setNumberFormat("@");
    dashSheet.getRange(2, 7, outRows.length, 3).setNumberFormat("@");
    dashSheet.getRange(2, 5, outRows.length, 1).setNumberFormat("0.00");

    var dataRange = dashSheet.getRange(2, 1, outRows.length, DASHBOARD_HEADERS.length);
    dataRange.setValues(outRows);
    dataRange.setBackgrounds(bgColors);
    dataRange.setVerticalAlignment("middle");
    dataRange.setHorizontalAlignment("center");

    dashSheet.getRange(1, 1, outRows.length + 1, DASHBOARD_HEADERS.length).createFilter();
  }

  var widths = [175, 85, 100, 135, 160, 150, 145, 165, 165];
  for (var w = 0; w < widths.length; w++) {
    dashSheet.setColumnWidth(w + 1, widths[w]);
  }

  return { uniqueQuestions: outRows.length, reviewQuestions: reviewCount };
}

/**
 * Mengambil data Dashboard lengkap (beserta history kemunculan & lineage Parent-Child)
 * untuk ditampilkan oleh index.html.
 */
function getDashboardData() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var logSheet = ensureLogSheet_(ss);
  var reviewSheet = ensureReviewSheet_(ss);
  var agg = aggregateRecords_(logSheet, reviewSheet);
  var records = agg.records;

  var hardCount = 0;
  var easyCount = 0;
  var reviewedCount = 0;
  for (var i = 0; i < records.length; i++) {
    if (records[i].highlight_type === "hard") hardCount += 1;
    if (records[i].highlight_type === "easy") easyCount += 1;
    if (records[i].status === "Reviewed") reviewedCount += 1;
  }

  return {
    status: "ok",
    updated_at: formatDateDDMMMYYYY_(new Date()),
    summary: {
      unique_questions: records.length,
      review_questions: hardCount + easyCount,
      too_difficult_questions: hardCount,
      too_easy_questions: easyCount,
      reviewed_questions: reviewedCount,
      normal_questions: records.length - (hardCount + easyCount + reviewedCount),
      exam_sessions: agg.examSessions,
      total_log_rows: agg.totalLogRows
    },
    items: records
  };
}

function styleHeaderRange_(range) {
  range
    .setBackground("#0B2545")
    .setFontColor("#FFFFFF")
    .setFontWeight("bold")
    .setHorizontalAlignment("center")
    .setVerticalAlignment("middle");
}
