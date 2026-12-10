// AurI-3310 world leaderboard: one row per player and game, best score only.
const GIOCHI = ['snake', 'volo', 'corsie', 'incastro', 'rompimuro', 'trefila', 'salisali', 'catapulta'];
const MAX_PUNTI = 99999;
const BAD = ['cazz', 'mink', 'minchi', 'stronz', 'merd', 'puttan', 'troi', 'figa', 'fica', 'vaffa', 'fanculo',
  'coglion', 'culo', 'froci', 'negr', 'porcodi', 'diocan', 'madon', 'bastard', 'zocol', 'pompin', 'fuck', 'fuk',
  'shit', 'bitch', 'cunt', 'pusi', 'whore', 'slut', 'nig', 'fagot', 'rape', 'nazi', 'hitler', 'porn', 'sex',
  'penis', 'vagina', 'tits', 'bob', 'wank', 'twat', 'ashole'];
const LEET = { '4': 'a', '@': 'a', '3': 'e', '0': 'o', '1': 'i', '!': 'i', '5': 's', '$': 's', '7': 't', '8': 'b',
  '9': 'g', '6': 'g', '2': 'z', 'k': 'c', 'y': 'i', 'j': 'i', 'x': 'cs' };

function norm(s) {
  let out = '';
  for (const c0 of s.toLowerCase()) {
    const c = LEET[c0] || c0;
    if (c[0] >= 'a' && c[0] <= 'z' && (!out || out[out.length - 1] !== c[c.length - 1])) out += c;
  }
  return out;
}

// Un testo che comincia con = + - @ nel foglio diventerebbe una formula (formula injection): si neutralizza.
function pulito(v, max) {
  const s = String(v || '').replace(/[\x00-\x1f]/g, ' ').slice(0, max);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

// Limite di frequenza con la cache dello script: true se la chiave e' gia' stata usata da poco.
function troppoPresto(chiave, secondi) {
  const c = CacheService.getScriptCache();
  if (c.get(chiave)) return true;
  c.put(chiave, '1', secondi);
  return false;
}

// Stessa firma del telefono (FNV-1a di gioco|nome|punti|chiave): ferma chi scrive a mano l'indirizzo.
// La chiave (SEGNO_CHIAVE nelle Proprieta' dello script) e' quella di scores_key nel config, vuota se non c'e'.
function firmaGiusta(gioco, nome, punti, firma) {
  const k = PropertiesService.getScriptProperties().getProperty('SEGNO_CHIAVE') || '';
  const s = gioco + '|' + nome + '|' + punti + '|' + k;
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return ('00000000' + h.toString(16)).slice(-8) === String(firma || '');
}

function risposta(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

// --- Registro del simulatore: quando qualcosa va storto la pagina manda le ultime righe (niente dati
// personali: app aperta, modello, browser, errori). Si leggono con ?leggi=<chiave>; la chiave sta nelle
// Proprieta' dello script (REGISTRO_CHIAVE, fissata dalla prima lettura), mai nel codice pubblico.
function foglioRegistro() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  return ss.getSheetByName('Registro') || ss.insertSheet('Registro');
}

function registro(p) {
  const testo = pulito(p.registro, 6000);
  const sessione = pulito(p.sessione, 16);
  const motivo = pulito(p.motivo, 120);
  if (!testo) return risposta({ ok: false });
  // niente riempimento del foglio: un invio ogni 10 s per sessione e al massimo 120 al minuto in tutto
  if (troppoPresto('reg_' + sessione, 10)) return risposta({ ok: false, errore: 'presto' });
  const minuto = 'reg_min_' + Math.floor(Date.now() / 60000);
  const c = CacheService.getScriptCache();
  const n = parseInt(c.get(minuto) || '0', 10) + 1;
  c.put(minuto, String(n), 120);
  if (n > 120) return risposta({ ok: false, errore: 'presto' });
  const f = foglioRegistro();
  f.appendRow([new Date(), sessione, motivo, testo]);
  if (f.getLastRow() > 2000) f.deleteRows(1, f.getLastRow() - 2000);   // tiene le ultime 2000
  return risposta({ ok: true });
}

function leggiRegistro(p) {
  // la prima lettura (dal PC del progetto) fissa la chiave; da li' in poi serve sempre quella
  const props = PropertiesService.getScriptProperties();
  let chiave = props.getProperty('REGISTRO_CHIAVE');
  if (!chiave && String(p.leggi).length >= 20) { chiave = String(p.leggi); props.setProperty('REGISTRO_CHIAVE', chiave); }
  if (!chiave || p.leggi !== chiave) return risposta({ errore: 'chiave' });
  const f = foglioRegistro();
  const n = Math.min(200, parseInt(p.n || '30', 10) || 30);
  const da = Math.max(1, f.getLastRow() - n + 1);
  const righe = f.getLastRow() ? f.getRange(da, 1, f.getLastRow() - da + 1, 4).getValues() : [];
  return risposta({ righe: righe.map(r => [String(r[0]), r[1], r[2], r[3]]) });
}

// --- Suonerie di tutti (Compositore): foglio "suonerie" con data, nome, titolo, notazione, bpm.
// Solo notazione del Compositore, niente dati personali; stessa firma e stesso filtro dei nomi della classifica.
const MAX_NOTE = 100;
const TOKEN_OK = /^(-|(c|c#|d|d#|e|f|f#|g|g#|a|a#|b)[4-7]):(1|2|4|8|16|32)\.?$/;

function notaOk(note) {
  const t = note.split(' ');
  return note.length <= 800 && t.length >= 1 && t.length <= MAX_NOTE && t.every(x => TOKEN_OK.test(x));
}

function firmaSuoneria(nome, titolo, note, bpm, firma) {
  const k = PropertiesService.getScriptProperties().getProperty('SEGNO_CHIAVE') || '';
  const s = 'suoneria|' + nome + '|' + titolo + '|' + note + '|' + bpm + '|' + k;
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return ('00000000' + h.toString(16)).slice(-8) === String(firma || '');
}

function foglioSuonerie() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let f = ss.getSheetByName('suonerie');
  if (!f) { f = ss.insertSheet('suonerie'); f.appendRow(['data', 'nome', 'titolo', 'notazione', 'bpm']); }
  return f;
}

function suonerie(p) {
  const f = foglioSuonerie();
  const nome = String(p.nome || '').trim();
  if (nome) {
    const titolo = String(p.titolo || '').trim();
    const note = String(p.note || '').trim().replace(/\s+/g, ' ');
    const bpm = parseInt(p.bpm, 10);
    const ok = nome.length >= 3 && nome.length <= 10 && /^[A-Za-z0-9][A-Za-z0-9 ._-]*$/.test(nome) &&
      titolo.length >= 1 && titolo.length <= 12 && /^[A-Za-z0-9][A-Za-z0-9 .,!?'_-]*$/.test(titolo) &&
      !BAD.some(w => norm(nome).indexOf(norm(w)) >= 0 || norm(titolo).indexOf(norm(w)) >= 0) &&
      bpm >= 40 && bpm <= 300 && notaOk(note) && firmaSuoneria(nome, titolo, note, bpm, p.firma);
    if (!ok) return risposta({ errore: 'suoneria' });
    // una pubblicazione al minuto per nome, al massimo 30 al minuto in tutto
    if (troppoPresto('su_' + nome.toLowerCase(), 60)) return risposta({ errore: 'presto' });
    const minuto = 'su_min_' + Math.floor(Date.now() / 60000);
    const c = CacheService.getScriptCache();
    const n = parseInt(c.get(minuto) || '0', 10) + 1;
    c.put(minuto, String(n), 120);
    if (n > 30) return risposta({ errore: 'presto' });
    const lock = LockService.getScriptLock();
    lock.waitLock(5000);
    try {
      f.appendRow([new Date(), pulito(nome, 10), pulito(titolo, 12), pulito(note, 800), bpm]);
      if (f.getLastRow() > 2001) f.deleteRows(2, f.getLastRow() - 2001);   // tiene le ultime 2000
    } finally {
      lock.releaseLock();
    }
  }
  const tot = f.getLastRow() - 1;
  const n = Math.min(30, tot);
  const righe = n > 0 ? f.getRange(f.getLastRow() - n + 1, 2, n, 4).getValues() : [];
  // piu' recenti prima; una riga cancellata a mano o rovinata nel foglio non arriva ai telefoni
  const out = righe.reverse()
    .map(r => [String(r[0]).replace(/^'/, ''), String(r[1]).replace(/^'/, ''), String(r[2]), parseInt(r[3], 10)])
    .filter(r => r[0] && r[1] && notaOk(r[2]) && r[3] >= 40 && r[3] <= 300);
  return risposta({ suonerie: out });
}

// --- Votazioni delle suonerie (pagina suonerie.html del sito): foglio "voti" con l'ultimo voto di ogni
// visitatore su ogni brano. 1 giusta/bella, 2 quasi, 3 sbagliata/non piace, 4 non la conosco, 5 titolo errato/copia.
// Un brano e' validato dalla pagina con almeno 5 voti concordi e l'80% di accordo (il 4 non conta).
function idSuoneria(data) { return 's' + new Date(data).getTime().toString(36); }

function foglioVoti() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let f = ss.getSheetByName('voti');
  if (!f) { f = ss.insertSheet('voti'); f.appendRow(['data', 'utente', 'brano', 'voto']); }
  return f;
}

function voto(p) {
  const u = String(p.utente || ''), b = String(p.brano || ''), v = parseInt(p.v, 10);
  if (!/^[a-z0-9]{12,40}$/.test(u) || !/^[A-Za-z0-9_-]{1,40}$/.test(b) || !(v >= 1 && v <= 5)) return risposta({ errore: 'voto' });
  if (troppoPresto('vo_' + u, 1)) return risposta({ errore: 'presto' });
  const lock = LockService.getScriptLock();
  lock.waitLock(5000);
  try {
    const f = foglioVoti();
    const righe = f.getLastRow() > 1 ? f.getRange(2, 2, f.getLastRow() - 1, 2).getValues() : [];
    let i = righe.findIndex(r => r[0] === u && r[1] === b);
    if (i < 0) f.appendRow([new Date(), u, b, v]);
    else f.getRange(i + 2, 1, 1, 4).setValues([[new Date(), u, b, v]]);
  } finally {
    lock.releaseLock();
  }
  CacheService.getScriptCache().remove('stato_voti');
  return risposta({ ok: true });
}

function statoVoti() {
  const c = CacheService.getScriptCache();
  const tenuto = c.get('stato_voti');
  if (tenuto) return ContentService.createTextOutput(tenuto).setMimeType(ContentService.MimeType.JSON);
  const f = foglioVoti();
  const righe = f.getLastRow() > 1 ? f.getRange(2, 1, f.getLastRow() - 1, 4).getValues() : [];
  const ora = new Date(), inizio = new Date(ora.getFullYear(), ora.getMonth(), 1);
  const voti = {}, mese = {}, utenti = {};
  righe.forEach(r => {
    const b = r[2], v = parseInt(r[3], 10);
    if (!(v >= 1 && v <= 5)) return;
    utenti[r[1]] = 1;
    (voti[b] = voti[b] || [0, 0, 0, 0, 0, 0])[v]++;
    if (v === 1 && new Date(r[0]) >= inizio) mese[b] = (mese[b] || 0) + 1;
  });
  const out = JSON.stringify({ voti: voti, mese: mese, utenti: Object.keys(utenti).length });
  c.put('stato_voti', out, 30);
  return ContentService.createTextOutput(out).setMimeType(ContentService.MimeType.JSON);
}

// Tutte le suonerie pubblicate con un id stabile (la data), per la pagina del sito.
function suonerieTutte() {
  const f = foglioSuonerie();
  const n = f.getLastRow() - 1;
  const righe = n > 0 ? f.getRange(2, 1, n, 5).getValues() : [];
  return risposta({ suonerie: righe
    .map(r => [idSuoneria(r[0]), String(r[1]).replace(/^'/, ''), String(r[2]).replace(/^'/, ''), String(r[3]), parseInt(r[4], 10), new Date(r[0]).getTime()])
    .filter(r => r[1] && r[2] && notaOk(r[3]) && r[4] >= 40 && r[4] <= 300).reverse() });
}

function doGet(e) {
  const p = e.parameter || {};
  if (p.voto) return voto(p);
  if (p.stato) return statoVoti();
  if (p.suonerie && p.tutte && !p.nome) return suonerieTutte();
  if (p.registro) return registro(p);
  if (p.leggi) return leggiRegistro(p);
  if (p.suonerie) return suonerie(p);
  const gioco = String(p.gioco || '');
  if (GIOCHI.indexOf(gioco) < 0) return risposta({ errore: 'gioco' });
  const foglio = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  const nome = String(p.nome || '').trim();
  const punti = parseInt(p.punti, 10);
  if (nome) {
    const n = norm(nome);
    const ok = nome.length >= 3 && nome.length <= 10 && /^[A-Za-z0-9][A-Za-z0-9 ._-]*$/.test(nome) &&
      punti > 0 && punti <= MAX_PUNTI && !BAD.some(w => n.indexOf(norm(w)) >= 0) &&
      firmaGiusta(gioco, nome, punti, p.firma) && !troppoPresto('pt_' + gioco + '_' + nome.toLowerCase(), 5);
    if (ok) {
      const lock = LockService.getScriptLock();
      lock.waitLock(5000);
      try {
        const righe = foglio.getDataRange().getValues();
        let trovata = -1;
        for (let i = 0; i < righe.length; i++) {
          if (righe[i][0] === gioco && String(righe[i][1]).toLowerCase() === nome.toLowerCase()) { trovata = i; break; }
        }
        if (trovata < 0) foglio.appendRow([gioco, nome, punti, new Date()]);
        else if (punti > righe[trovata][2]) foglio.getRange(trovata + 1, 3, 1, 2).setValues([[punti, new Date()]]);
      } finally {
        lock.releaseLock();
      }
    }
  }
  const top = foglio.getDataRange().getValues()
    .filter(r => r[0] === gioco && r[2] > 0)
    .sort((a, b) => b[2] - a[2]).slice(0, 10)
    .map(r => [r[1], r[2]]);
  return risposta({ top: top });
}
