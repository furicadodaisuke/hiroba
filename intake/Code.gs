/**
 * まいばら活動ひろば：情報を受け取るフォーム
 * 1. 「準備」を1回だけ実行する（フォームと一覧ができる）
 * 2. ウェブアプリとしてデプロイする（アクセスできるユーザー：全員）
 */
const NOTIFY = 'furicadodaisuke@gmail.com'; // お知らせの届け先
const COLS = ['ID', '公開', '届いた日時', '種類', '団体名', 'タイトル', '分野', '開催日', '終了日', '時間', '場所', '申込締切', '内容', 'URL', '連絡先（ページには出ない）'];
const KINDS = { 'イベント': 'event', 'ボランティア募集': 'volunteer', '団体の紹介': 'group' };
const CATS = { '子ども・若者': 'k', '地域づくり': 'c', '福祉・居場所': 'w', '環境・里山': 'n', '文化・歴史': 'b', 'スポーツ・健康': 's' };

function 準備() {
  const props = PropertiesService.getScriptProperties();
  if (props.getProperty('SHEET')) { console.log('準備は済んでいます。\nフォーム：' + props.getProperty('FORM') + '\n一覧：' + SpreadsheetApp.openById(props.getProperty('SHEET')).getUrl()); return; }

  const form = FormApp.create('まいばら活動ひろば 情報を送る');
  form.setDescription('米原の市民活動の情報を受け付けています。内容を確認してから、ページに載せます。連絡先はページに載りません。\n作成・責任者：ふりかど大祐（米原市議会議員）');
  form.setConfirmationMessage('ありがとうございます。内容を確認してから載せます。');
  form.setCollectEmail(false);
  if (form.setPublished) form.setPublished(true);
  const url = FormApp.createTextValidation().requireTextIsUrl().setHelpText('https:// から始まるアドレスを入れてください').build();
  form.addListItem().setTitle('種類').setChoiceValues(Object.keys(KINDS)).setRequired(true);
  form.addTextItem().setTitle('団体名').setRequired(true);
  form.addTextItem().setTitle('タイトル').setHelpText('イベントや募集の名前。団体の紹介なら、団体名を入れてください').setRequired(true);
  form.addListItem().setTitle('分野').setChoiceValues(Object.keys(CATS)).setRequired(true);
  form.addDateItem().setTitle('開催日').setHelpText('イベントは必ず入れてください');
  form.addDateItem().setTitle('終了日').setHelpText('2日以上のときだけ');
  form.addTextItem().setTitle('時間').setHelpText('例：10:00〜12:00');
  form.addTextItem().setTitle('場所');
  form.addDateItem().setTitle('申込締切');
  form.addParagraphTextItem().setTitle('内容').setHelpText('対象、参加費、申込方法など。200字くらいまで').setRequired(true);
  form.addTextItem().setTitle('URL').setHelpText('SNSの投稿やホームページがあれば').setValidation(url);
  form.addTextItem().setTitle('連絡先').setHelpText('お名前と、メールか電話番号。確認のために使います。ページには載りません').setRequired(true);
  form.addCheckboxItem().setTitle('確認').setChoiceValues(['団体の了解を得て送っています。内容がページに公開されることに同意します']).setRequired(true);

  const book = SpreadsheetApp.create('まいばら活動ひろば 届いた情報');
  const sheet = book.getSheets()[0].setName('届いた情報');
  sheet.getRange(1, 1, 1, COLS.length).setValues([COLS]).setFontWeight('bold');
  sheet.setFrozenRows(1);
  props.setProperties({ SHEET: book.getId(), FORM: form.getPublishedUrl(), SECRET: Utilities.getUuid() + Utilities.getUuid() });
  ScriptApp.newTrigger('届いたとき').forForm(form).onFormSubmit().create();
  console.log('できました。\nフォーム：' + form.getPublishedUrl() + '\n一覧：' + book.getUrl());
}

function 届いたとき(e) {
  const a = {};
  e.response.getItemResponses().forEach(r => a[r.getItem().getTitle()] = String(r.getResponse() || ''));
  const id = Utilities.getUuid();
  const row = [id, false, Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyy-MM-dd HH:mm'), a['種類'], a['団体名'], a['タイトル'], a['分野'], a['開催日'], a['終了日'], a['時間'], a['場所'], a['申込締切'], a['内容'], a['URL'], a['連絡先']].map(文字にする_);
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  const sheet = 一覧_(), n = sheet.getLastRow() + 1;
  sheet.getRange(n, 1, 1, COLS.length).setNumberFormat('@');
  sheet.getRange(n, 2).setNumberFormat('General').insertCheckboxes();
  sheet.getRange(n, 1, 1, COLS.length).setValues([row]);
  SpreadsheetApp.flush(); lock.releaseLock();

  const page = PropertiesService.getScriptProperties().getProperty('APP');
  const body = '活動ひろばに情報が届きました。\n\n' + COLS.slice(3).map((c, i) => '■' + c + '\n' + (String(row[i + 3]).replace(/^'(?=[=+\-@])/, '') || '（なし）')).join('\n\n') +
    (page ? '\n\n----------\n内容を確認して公開する\n' + page + '?id=' + id + '&k=' + 鍵_(id) : '') +
    '\n\n文章を直してから公開するときは、一覧で直して「公開」にチェックを入れてください\n' + sheet.getParent().getUrl();
  MailApp.sendEmail({ to: NOTIFY, subject: '【活動ひろば】' + String(a['種類']) + '：' + String(a['タイトル']).slice(0, 60), body: body, name: 'まいばら活動ひろば' });
}

function doGet(e) {
  const p = (e && e.parameter) || {}, props = PropertiesService.getScriptProperties();
  if (!props.getProperty('APP')) { // 最初に開かれたとき、お知らせメールに使うアドレスを覚える
    const u = ScriptApp.getService().getUrl();
    if (/\/exec$/.test(u)) props.setProperty('APP', u);
  }
  if (p.id) return 確認画面_(p.id, p.k);
  const list = 行を読む_().filter(r => r['公開'] === 'TRUE').map(r => ({
    kind: KINDS[r['種類']] || '', org: r['団体名'], title: r['タイトル'], cat: CATS[r['分野']] || 'c', date: r['開催日'], end: r['終了日'],
    time: r['時間'], place: r['場所'], dead: r['申込締切'], detail: r['内容'], url: r['URL'], at: r['届いた日時'].slice(0, 10)
  })).filter(x => x.kind);
  return ContentService.createTextOutput(JSON.stringify({ items: list })).setMimeType(ContentService.MimeType.JSON);
}

function 確認画面_(id, k) {
  const r = k === 鍵_(id) && 行を読む_().find(x => x['ID'] === id);
  if (!r) return HtmlService.createHtmlOutput('<p>この情報は見つかりませんでした。</p>').setTitle('活動ひろば');
  const t = HtmlService.createTemplate(
    '<meta name="viewport" content="width=device-width"><style>body{font:16px/1.7 sans-serif;max-width:640px;margin:auto;padding:16px}dt{color:#555;font-size:14px;margin-top:12px}dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}button{font:inherit;font-weight:700;padding:12px 24px;margin:20px 8px 0 0;border:0;border-radius:24px;background:#1b6b47;color:#fff}#x{background:#eee;color:#222}</style>' +
    '<h1 style="font-size:22px">公開してよいか確認</h1><p id="s"><?= r["公開"] === "TRUE" ? "今は公開中です。" : "まだ公開していません。" ?></p><dl><? cols.forEach(function(c){ if (r[c]) { ?><dt><?= c ?></dt><dd><?= r[c] ?></dd><? } }) ?></dl>' +
    '<button id="o">公開する</button><button id="x">公開しない</button><p id="m" role="status"></p>' +
    '<script>var id=<?!= JSON.stringify(id).replace(/</g,"\\\\u003c") ?>,k=<?!= JSON.stringify(k).replace(/</g,"\\\\u003c") ?>;function go(v){document.getElementById("m").textContent="保存しています…";google.script.run.withSuccessHandler(function(t){document.getElementById("m").textContent=t;document.getElementById("s").textContent=""}).withFailureHandler(function(){document.getElementById("m").textContent="保存できませんでした。一覧のシートでチェックしてください。"}).公開を変える(id,k,v)}document.getElementById("o").onclick=function(){go(true)};document.getElementById("x").onclick=function(){go(false)};</script>');
  t.r = r; t.id = id; t.k = k; t.cols = COLS.slice(3);
  return t.evaluate().setTitle('活動ひろば：公開の確認');
}

function 公開を変える(id, k, v) {
  if (k !== 鍵_(id)) throw new Error('リンクが正しくありません');
  const sheet = 一覧_(), i = 行を読む_().findIndex(x => x['ID'] === id);
  if (i < 0) throw new Error('見つかりません');
  sheet.getRange(i + 2, 2).setValue(v === true);
  return v === true ? '公開しました。ページを開き直すと載っています。' : '公開しない状態にしました。';
}

function 一覧_() { return SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty('SHEET')).getSheetByName('届いた情報'); }
function 行を読む_() {
  const v = 一覧_().getDataRange().getDisplayValues();
  return v.slice(1).map(r => { const o = {}; COLS.forEach((c, i) => o[c] = r[i].replace(/^'(?=[=+\-@])/, '')); return o; });
}
function 文字にする_(v) { return typeof v === 'string' && /^[=+\-@]/.test(v) ? "'" + v : (v === undefined ? '' : v); }
function 鍵_(id) {
  return Utilities.base64EncodeWebSafe(Utilities.computeHmacSha256Signature(String(id), PropertiesService.getScriptProperties().getProperty('SECRET'))).replace(/=+$/, '');
}
