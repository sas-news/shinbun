const $ = (s, e = document) => e.querySelector(s);
const $$ = (s, e = document) => [...e.querySelectorAll(s)];
const KEY = "shinbun-draft";
const KIND = { トップ: ["news", 1], 準トップ: ["news", 2], 記事: ["news", 3], 短信: ["news", 4], 囲み: ["box", 3], コラム: ["column", 3], 社説: ["editorial", 3] };
const BLANK = "□"; // まだ書いていない所の印
const photos = new WeakMap(); // 記事の欄 → { name, file }
const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
const info = await fetch("info.json").then((r) => r.json());
let serial = 0;

// --- 組版の作業場とのやりとり ---
let worker, calls = new Map();
function call(op, args = {}, transfer = []) {
  if (!worker) {
    worker = new Worker("worker.js", { type: "module" });
    worker.onmessage = ({ data }) => {
      if (data.type === "progress") return data.step < data.total && status("load", `${data.text}(${data.step + 1}/${data.total})`);
      const c = calls.get(data.id);
      calls.delete(data.id);
      data.error === undefined ? c.ok(data.result) : c.ng(new Error(data.error));
    };
    worker.onerror = () => {
      for (const c of calls.values()) c.ng(new Error("組版の準備ができませんでした。通信を確かめて、ページを読み込み直してください。"));
      calls.clear();
      worker.terminate();
      worker = null;
    };
  }
  const id = ++serial;
  return new Promise((ok, ng) => { calls.set(id, { ok, ng }); worker.postMessage({ id, op, args }, transfer); });
}

// --- 書いたものを紙面へ ---
// 書くたびに素早く組み(draft)、手が止まったら案を比べて仕上げる。
let rev = 0, drawn = -1, done = -1, touched = 0, variant = 0, running = null, report = null;
function touch({ rough = true, now = false } = {}) {
  rev++;
  if (!rough) drawn = rev;
  touched = now ? 0 : Date.now();
  running ??= loop().finally(() => (running = null));
}
async function loop() {
  while (done !== rev) {
    const at = rev, draft = drawn !== rev;
    if (!draft) {
      const rest = touched + 900 - Date.now();
      if (rest > 0) { await wait(Math.min(rest, 100)); continue; }
    }
    status(draft ? "busy" : "finish", draft ? "反映しています" : "仕上げています");
    try {
      const rep = await call("render", { edition: manuscript(), option: { paper: $("#size").value, color: $("#color").checked, ads: $("#ads").checked, variant, draft } });
      if (rep.later) continue;
      if (rep.images.length || rep.same) await show(rep);
      showError();
      drawn = at;
      if (!draft) done = at;
    } catch (e) {
      showError(e.message);
      drawn = done = at; // 直してもらうまで、前の紙面を残す
    }
  }
  status("ok", "反映しました");
}
/** 仕上げまで終わるのを待つ。 */
async function settle() {
  touched = 0;
  while (running) await running;
}

function status(kind, text) {
  $("#status").className = kind;
  $("#status span").textContent = text;
}
function showError(m) {
  $("#error").hidden = !m;
  $("#error").textContent = m ?? "";
}

async function show(rep) {
  report = rep;
  const old = $$("#pages figure");
  const next = await Promise.all(rep.sections.map(async (name, i) => {
    if (rep.same && old[i]) return old[i];
    const img = Object.assign(new Image(), { src: URL.createObjectURL(new Blob([rep.images[i]], { type: "image/jpeg" })), alt: `${i + 1}ページ(${name})` });
    await img.decode(); // 読み終えてから入れ替え、ちらつきを防ぐ
    const f = document.createElement("figure");
    f.append(img);
    return f;
  }));
  next.forEach((f, i) => {
    $$("button", f).forEach((b) => b.remove());
    for (const a of rep.areas.filter((x) => x.page === i + 1)) {
      const li = a.id && document.getElementById(a.id.replace(/\+/g, ""));
      a.rects.forEach(([x, y, w, h], n) => {
        const b = Object.assign(document.createElement("button"), { type: "button", tabIndex: n || i ? -1 : 0, title: "押すと直せます" });
        b.setAttribute("aria-label", a.id ? `「${li ? name(li) : ""}」を直す` : "題字と天気を直す");
        b.dataset.of = li ? li.id : "about";
        Object.assign(b.style, { left: x * 100 + "%", top: y * 100 + "%", width: w * 100 + "%", height: h * 100 + "%" });
        f.append(b);
      });
    }
  });
  const gone = rep.same ? [] : old.map((f) => $("img", f).src);
  if (!rep.same || old.length !== next.length) $("#pages").replaceChildren(...next);
  gone.forEach((u) => u.startsWith("blob:") && URL.revokeObjectURL(u));
  mark();
  const tips = [...rep.advice.filter((t) => !t.includes(BLANK)), ...rep.warnings.filter((w) => !w.includes("見本広告"))];
  if (unwritten()) tips.unshift(`${BLANK}は、まだ書いていない所です。使わない記事は削除してください`);
  $("#advice").hidden = !tips.length;
  $("#advice summary").textContent = `${rep.ready ? "さらに良くするには" : "新聞らしくするには"}(${tips.length}件)`;
  $("#advice ul").replaceChildren(...tips.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
}

/** 開いている記事が紙面のどこにあるかを、色で示す。 */
function mark() {
  const id = $(".item.open")?.id;
  $$("#pages button").forEach((b) => b.classList.toggle("on", b.dataset.of === id));
}
function toArea() {
  const b = $("#pages button.on");
  if (b && document.body.classList.contains("zoom")) b.scrollIntoView({ block: "start", inline: "center", behavior: "smooth" });
}

// --- 入力欄 ---
const field = (li, k) => $(`[data-k=${k}]`, li);
const size = (li) => field(li, "body").value.replace(/\s/g, "").length;
const name = (li) => field(li, "headline").value.trim();
const used = (li) => name(li) || size(li);
const unwritten = () => { const all = $$("#articles > li"); return !all.length || all.some((li) => !name(li) || !size(li)); };

function target(li) {
  const kind = field(li, "kind").value, front = !field(li, "section").value;
  const list = info.lengths[front ? "front_page_guide" : "inner_page_guide"];
  if (kind === "社説") return [450, 550];
  if (kind === "コラム") return info.lengths.front_page_guide.at(-1).body_chars;
  if (kind === "囲み") return [130, 250];
  const i = KIND[kind][1] - 1;
  return list[front ? i : [0, 0, 1, 3][i]].body_chars;
}

function refresh() {
  let front = 0;
  for (const li of $$("#articles > li")) {
    const n = size(li), [lo, hi] = target(li), p = $(".length", li);
    const state = n >= lo * 0.9 && n <= hi * 1.15 ? " ok" : n && n < lo * 0.7 ? " short" : "";
    $(".tag", li).textContent = field(li, "kind").value;
    $(".name", li).textContent = name(li) || "見出しなし";
    $(".name", li).classList.toggle("none", !name(li));
    p.textContent = `${n}字`;
    p.className = "length" + state;
    $(".hint", li).textContent = n < lo * 0.9 ? `${n}字。目安は${lo}〜${hi}字なので、あと${lo - n}字ほど` : n > hi * 1.15 ? `${n}字。目安の${lo}〜${hi}字より長めです` : `${n}字。ちょうどよい長さです`;
    $(".hint", li).className = "hint" + state;
    if (!field(li, "section").value) front += n;
  }
  const [lo, hi] = info.lengths.front_page_total_chars;
  $("#total").textContent = `1面は合計${front}字(目安 ${lo}〜${hi}字)`;
  $("#about .name").textContent = $("#paper").value || "日日新聞";
}

/** 書きかけをこのブラウザーに残し、紙面へ反映する。写真は残らない。 */
function edited() {
  refresh();
  try { localStorage.setItem(KEY, JSON.stringify(collect())); } catch { /* 保存できない設定でも、入力は続けられる */ }
  touch();
}

/** 1つだけ開き、ほかは畳む。 */
function openItem(item, focus) {
  for (const x of $$(".item")) {
    const on = x === item;
    x.classList.toggle("open", on);
    $(".edit", x).hidden = !on;
    $(".row", x).setAttribute("aria-expanded", on);
  }
  mark();
  if (!item) return;
  if (focus) {
    document.body.dataset.view = "write";
    const k = item.id === "about" ? $("#paper") : field(item, name(item) ? "body" : "headline");
    k.focus({ preventScroll: true });
  } else toArea();
  item.scrollIntoView({ block: "nearest" });
}

async function setPhoto(li, file) {
  const img = $(".photo img", li);
  let p = null;
  if (file) {
    const data = await jpeg(file);
    p = { name: file.name, file: `photo${++serial}.jpg` };
    img.src = URL.createObjectURL(new Blob([data]));
    call("photo", { name: p.file, data }, [data]).catch(() => {}); // 準備に失敗したときは、紙面を組む側で知らせる
  } else if (img.src) {
    URL.revokeObjectURL(img.src);
    img.removeAttribute("src");
  }
  p ? photos.set(li, p) : photos.delete(li);
  img.hidden = $(".caption", li).hidden = $("[data-do=unphoto]", li).hidden = !p;
  $(".file", li).firstChild.data = p ? "写真を替える" : "写真を選ぶ";
}

function addArticle(a = {}) {
  const li = $("#article").content.firstElementChild.cloneNode(true);
  li.id = `a${++serial}`;
  $("#articles").append(li);
  const sec = field(li, "section");
  sec.add(new Option("1面", ""));
  for (const n of Object.keys(info.sections)) if (n !== "1面") sec.add(new Option(n));
  const name = Object.keys(KIND).find((k) => KIND[k][0] === (a.kind ?? "news") && (KIND[k][0] !== "news" || KIND[k][1] === (a.priority ?? 3)));
  field(li, "kind").value = name;
  if (a.section && a.section !== "1面" && !info.sections[a.section]) sec.add(new Option(a.section));
  sec.value = a.section && a.section !== "1面" ? a.section : "";
  field(li, "headline").value = a.headline ?? "";
  field(li, "sub").value = (a.subheads ?? []).join(" / ");
  field(li, "body").value = a.body ?? "";
  field(li, "caption").value = a.photo?.caption ?? "";
  return li;
}

function weatherRow(w = {}) {
  const d = document.createElement("div");
  for (const [k, ph] of [["area", "地名"], ["sky", "晴れのち曇り"], ["high", "最高"], ["low", "最低"], ["rain", "降水%"]]) {
    const i = document.createElement("input");
    Object.assign(i, { placeholder: ph, value: w[k] ?? "" });
    i.dataset.w = k;
    i.setAttribute("aria-label", ph === "晴れのち曇り" ? "空模様" : ph);
    if (!["area", "sky"].includes(k)) i.inputMode = "numeric";
    d.append(i);
  }
  $("#weather").append(d);
}

function fill(ed) {
  const today = new Date().toLocaleDateString("sv-SE");
  for (const k of ["paper", "number", "publisher"]) $("#" + k).value = ed[k] ?? "";
  $("#date").value = ed.date ?? today;
  $("#weather").replaceChildren();
  for (let i = 0; i < 4; i++) weatherRow(ed.weather?.[i]);
  $("#articles").replaceChildren();
  const list = (ed.articles ?? []).map((a) => addArticle(a));
  variant = 0;
  refresh();
  return list;
}

function collect() {
  const w = $$("#weather > div").map((d) => Object.fromEntries($$("input", d).map((i) => [i.dataset.w, i.value.trim()])))
    .filter((x) => x.area && x.sky)
    .map((x) => Object.fromEntries(Object.entries(x).filter(([, v]) => v !== "")));
  const ed = {
    paper: $("#paper").value.trim() || "日日新聞", date: $("#date").value, publisher: $("#publisher").value.trim(), weather: w,
    articles: $$("#articles > li").map((li) => {
      const [kind, priority] = KIND[field(li, "kind").value];
      return {
        id: li.id, kind, priority, section: field(li, "section").value || (kind === "editorial" ? "オピニオン" : null),
        headline: field(li, "headline").value.trim(), body: field(li, "body").value.trim(),
        subheads: field(li, "sub").value.split(/[/／]/).map((s) => s.trim()).filter(Boolean),
      };
    }),
  };
  if ($("#number").value) ed.number = +$("#number").value;
  if (!ed.date) delete ed.date;
  return ed;
}

/** 紙面に組む形。書いていない所は、目安の長さまで印で埋めて骨組みを見せる。
    書いている最中の短い本文も同じように埋め、文字を足すたびに割り付けが跳ねるのを防ぐ。 */
function manuscript() {
  const ed = collect();
  $$("#articles > li").forEach((li, i) => {
    const a = ed.articles[i], p = photos.get(li), [lo, hi] = target(li), n = size(li);
    if (p) a.photo = { path: p.file, caption: field(li, "caption").value.trim() };
    a.headline ||= BLANK.repeat(8);
    if (!n || (n < lo * 0.7 && document.activeElement === field(li, "body"))) a.body += BLANK.repeat(Math.round((lo + hi) / 2) - n);
  });
  if (!ed.articles.length) ed.articles = [{ headline: BLANK.repeat(8), body: BLANK.repeat(600), priority: 1 }];
  return ed;
}

async function loadSample() {
  try { localStorage.removeItem(KEY); } catch { /* 使えない設定なら何もない */ }
  const ed = await fetch("sample/sample.json").then((r) => r.json());
  const list = fill(ed);
  openItem(list[0]);
  await Promise.all(ed.articles.map(async (a, i) => {
    if (a.photo) await setPhoto(list[i], Object.assign(await fetch("sample/" + a.photo.path).then((r) => r.blob()), { name: a.photo.path }));
  }));
  touch({ rough: false, now: true });
}

async function jpeg(blob) {
  // 向きを直し、大きすぎる写真は刷るのに足りる大きさへ縮める
  const im = await createImageBitmap(blob).catch(() => { throw new Error("読めない形式の写真があります。JPEGかPNGにしてください。"); });
  const r = Math.min(1, 2400 / Math.max(im.width, im.height));
  const c = Object.assign(document.createElement("canvas"), { width: Math.round(im.width * r), height: Math.round(im.height * r) });
  const g = c.getContext("2d");
  g.fillStyle = "#fff";
  g.fillRect(0, 0, c.width, c.height);
  g.drawImage(im, 0, 0, c.width, c.height);
  return (await new Promise((ok) => c.toBlob(ok, "image/jpeg", 0.93))).arrayBuffer();
}

function download(name, blob) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// --- 原稿の読み書き ---
function markdown() {
  const ed = collect(), out = ["---", `題字: ${ed.paper}`];
  if (ed.date) out.push(`日付: ${ed.date}`);
  if (ed.number) out.push(`号数: ${ed.number}`);
  if (ed.publisher) out.push(`発行: ${ed.publisher}`);
  for (const w of ed.weather) out.push(`天気: ${["area", "sky", "high", "low", "rain"].map((k) => w[k]).filter((v) => v !== undefined).join(" ")}`);
  out.push("---", "");
  $$("#articles > li").forEach((li, i) => {
    const a = ed.articles[i], sec = field(li, "section").value, p = photos.get(li);
    if (!a.headline && !a.body) return;
    out.push(`# [${sec ? sec + "/" : ""}${field(li, "kind").value}] ${a.headline}`, ...a.subheads.map((s) => "## " + s));
    if (p) out.push(`![${field(li, "caption").value.trim()}](${p.name})`);
    out.push(a.body, "");
  });
  return out.join("\n");
}

function prompt() {
  const topic = $("#topic").value.trim();
  return `新聞の1面の原稿を書いてください。返事は、下の書式のMarkdownだけを1つのコードブロックに入れてください。

## 話題や材料
${topic || "(ここに話題や材料を書く)"}

材料にない事実、数字、発言、人名は作らないでください。分量に足りないときは、先に私へ質問してください。

## 書式
\`\`\`markdown
---
題字: ${$("#paper").value.trim() || "日日新聞"}
日付: ${$("#date").value}
---
# [トップ] 主見出し
## 脇見出し
本文。改行で段落が分かれる。

# [準トップ] 主見出し
## 脇見出し
本文。

# [記事] 主見出し
本文。

# [短信] 主見出し
本文。

# [コラム] 題名
本文。
\`\`\`

${info.guide.split("## 手順")[0].trim()}

## 本文の書き方${info.guide.split("## 本文の書き方")[1].split("## 写真、表、広告")[0].trimEnd()}
`;
}

async function openText(text) {
  const m = text.match(/```(?:markdown|md)?\s*\n([\s\S]*?)\n```/); // AIの返事ならコードブロックの中身だけを使う
  $("#open-error").textContent = "読み込んでいます。初回は少しかかります。";
  $("#open-go").disabled = true;
  try {
    const ed = await call("parse", { text: (m ? m[1] : text).trim() + "\n" });
    if (!ed.articles.length) throw new Error("記事が見つかりません。「# [トップ] 見出し」の形で始まっているか確かめてください。");
    openItem(fill(ed)[0]);
    edited();
    $("#open-dialog").close();
    $("#open-error").textContent = "";
  } catch (e) {
    $("#open-error").textContent = e.message;
  } finally {
    $("#open-go").disabled = false;
  }
}

// --- 操作 ---
$("#form").addEventListener("submit", (e) => e.preventDefault());
$("#form").addEventListener("input", (e) => e.target.type === "file" || (e.isComposing ? refresh() : edited())); // 変換中の文字は、決まってから反映する
$("#form").addEventListener("compositionend", edited);
$("#form").addEventListener("focusout", (e) => { // 書き終えた短い記事は、書いた分だけで組み直す
  const li = e.target.dataset.k === "body" && e.target.closest("li");
  if (li && size(li) && size(li) < target(li)[0] * 0.7) touch();
});
$("#form").addEventListener("change", async (e) => {
  const f = e.target.type === "file" && e.target.files[0];
  if (!f) return;
  try {
    await setPhoto(e.target.closest("li"), f);
    edited();
  } catch (err) { showError(err.message); }
  e.target.value = "";
});
$("#form").addEventListener("click", async (e) => {
  const row = e.target.closest(".row"), act = e.target.dataset.do, li = e.target.closest("li");
  if (row) return openItem(row.parentElement.classList.contains("open") ? null : row.parentElement);
  if (!act) return;
  if (act === "up") li.previousElementSibling?.before(li);
  if (act === "down") li.nextElementSibling?.after(li);
  if (act === "unphoto") await setPhoto(li);
  if (act === "remove") {
    if (used(li) && !confirm("この記事を削除しますか?")) return;
    li.remove();
  }
  edited();
});
$("#pages").addEventListener("click", (e) => e.target.dataset.of && openItem(document.getElementById(e.target.dataset.of), true));
$("#pages").addEventListener("mouseover", (e) => $$("#pages button").forEach((b) => b.classList.toggle("over", b.dataset.of === e.target.dataset?.of)));
$("#pages").addEventListener("mouseleave", () => $$("#pages .over").forEach((b) => b.classList.remove("over")));
const replace = () => !$$("#articles > li").some(size) || confirm("今の入力を消して入れ替えますか?");
$("#add").onclick = () => { const li = addArticle(); edited(); openItem(li, true); };
$("#blank").onclick = () => {
  if (!replace()) return;
  openItem(fill({ articles: [{ priority: 1 }, { priority: 2 }, { priority: 2 }, { priority: 3 }, { priority: 4 }, { kind: "column" }] })[0], true);
  edited();
};
$("#sample").onclick = () => replace() && loadSample().catch((e) => showError(e.message));
$("#variant").onclick = () => { variant++; touch({ rough: false, now: true }); };
$("#zoom").onclick = () => { $("#zoom").setAttribute("aria-pressed", document.body.classList.toggle("zoom")); toArea(); };
for (const k of ["color", "ads", "size"]) $("#" + k).onchange = () => touch({ rough: false, now: true });
$("#tabs").onclick = (e) => e.target.dataset.view && (document.body.dataset.view = e.target.dataset.view);
$("#open").onclick = () => $("#open-dialog").showModal();
$("#file").onchange = async (e) => { if (e.target.files[0]) $("#paste").value = await e.target.files[0].text(); };
$("#open-go").onclick = () => $("#paste").value.trim() ? openText($("#paste").value) : ($("#open-error").textContent = "原稿を選ぶか、貼り付けてください。");
$("#ai").onclick = () => $("#ai-dialog").showModal();
$("#to-open").onclick = () => { $("#ai-dialog").close(); $("#open-dialog").showModal(); };
$("#copy").onclick = async () => {
  try { await navigator.clipboard.writeText(prompt()); $("#copied").textContent = "コピーしました。AIに貼り付けてください。"; }
  catch { download("ai-irai.txt", new Blob([prompt()], { type: "text/plain" })); $("#copied").textContent = "コピーできなかったので、ファイルに保存しました。"; }
};
$("#save").addEventListener("click", async (e) => {
  const kind = e.target.closest("button")?.dataset.kind;
  if (!kind) return;
  $("#save").open = false;
  document.activeElement?.blur(); // 書いている途中の印を外す
  if (kind === "md") return download("genkou.md", new Blob([markdown()], { type: "text/markdown" }));
  if (unwritten() && !confirm(`まだ書いていない所が${BLANK}のまま入ります。使わない記事は削除できます。このまま保存しますか?`)) return;
  try {
    await settle();
    if (!$("#error").hidden) return;
    status("busy", "書き出しています");
    for (const f of await call("export", { kind })) download(f.name, new Blob([f.data], { type: f.name.endsWith("pdf") ? "application/pdf" : "image/jpeg" }));
    status("ok", "保存しました");
  } catch (err) { showError(err.message); }
});
document.addEventListener("click", (e) => $$(".menu[open]").forEach((m) => m.contains(e.target) || (m.open = false)));

let old;
try { old = JSON.parse(localStorage.getItem(KEY)); } catch { /* 壊れていれば見本から始める */ }
if (old?.articles?.some((a) => a.body)) {
  openItem(fill(old)[0]);
  touch({ now: true });
} else {
  await loadSample().catch((e) => showError(e.message));
}
