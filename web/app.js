const $ = (s, e = document) => e.querySelector(s);
const $$ = (s, e = document) => [...e.querySelectorAll(s)];
const KEY = "shinbun-draft";
const KIND = { トップ: ["news", 1], 準トップ: ["news", 2], 記事: ["news", 3], 短信: ["news", 4], 囲み: ["box", 3], コラム: ["column", 3], 社説: ["editorial", 3] };
const photos = new WeakMap(); // 記事の欄 → { name, blob }
const info = await fetch("info.json").then((r) => r.json());
let variant = 0, serial = 0, report = null, busy = false;

// --- 組版の作業場とのやりとり ---
let worker, calls = new Map();
function call(op, args = {}, transfer = []) {
  if (!worker) {
    worker = new Worker("worker.js", { type: "module" });
    worker.onmessage = ({ data }) => {
      if (data.type === "progress") return showProgress(data.text, data.step, data.total);
      const c = calls.get(data.id);
      calls.delete(data.id);
      data.error === undefined ? c.ok(data.result) : c.ng(new Error(data.error));
    };
    worker.onerror = () => {
      for (const c of calls.values()) c.ng(new Error("組版の準備ができませんでした。通信を確かめて、もう一度押してください。"));
      calls.clear();
      worker.terminate();
      worker = null;
    };
  }
  const id = ++serial;
  return new Promise((ok, ng) => { calls.set(id, { ok, ng }); worker.postMessage({ id, op, args }, transfer); });
}

// --- 入力欄 ---
const field = (li, k) => $(`[data-k=${k}]`, li);
const size = (li) => field(li, "body").value.replace(/\s/g, "").length;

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
    p.textContent = `${n}字(目安 ${lo}〜${hi}字)`;
    p.className = "length" + (n >= lo * 0.9 && n <= hi * 1.15 ? " ok" : n && n < lo * 0.7 ? " short" : "");
    if (!field(li, "section").value) front += n;
  }
  const [lo, hi] = info.lengths.front_page_total_chars;
  $("#total").textContent = `1面の合計 ${front}字(目安 ${lo}〜${hi}字)`;
}

/** 書きかけをこのブラウザーに残す。写真は残らない。 */
function edited() {
  refresh();
  try { localStorage.setItem(KEY, JSON.stringify(collect())); } catch { /* 保存できない設定でも、入力は続けられる */ }
}

function setPhoto(li, photo) {
  const img = $(".photo img", li);
  if (img.src) URL.revokeObjectURL(img.src);
  photo ? photos.set(li, photo) : photos.delete(li);
  img.hidden = $(".caption", li).hidden = $("[data-do=unphoto]", li).hidden = !photo;
  photo ? (img.src = URL.createObjectURL(photo.blob)) : img.removeAttribute("src");
  $(".file", li).firstChild.data = photo ? "写真を替える" : "写真を選ぶ";
}

function addArticle(a = {}) {
  const li = $("#article").content.firstElementChild.cloneNode(true);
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
  const list = (ed.articles ?? []).map(addArticle);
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
        kind, priority, section: field(li, "section").value || (kind === "editorial" ? "オピニオン" : null),
        headline: field(li, "headline").value.trim(), body: field(li, "body").value.trim(),
        subheads: field(li, "sub").value.split(/[/／]/).map((s) => s.trim()).filter(Boolean),
      };
    }),
  };
  if ($("#number").value) ed.number = +$("#number").value;
  if (!ed.date) delete ed.date;
  return ed;
}

async function loadSample() {
  try { localStorage.removeItem(KEY); } catch { /* 使えない設定なら何もない */ }
  const ed = await fetch("sample/sample.json").then((r) => r.json());
  const list = fill(ed);
  await Promise.all(ed.articles.map(async (a, i) => {
    if (a.photo) setPhoto(list[i], { name: a.photo.path, blob: await fetch("sample/" + a.photo.path).then((r) => r.blob()) });
  }));
}

// --- 組む ---
function showProgress(text, step, total) {
  $("#progress").hidden = false;
  const bar = $("#progress progress");
  step === undefined || step === total ? bar.removeAttribute("value") : (bar.value = step);
  $("#progress p").textContent = text;
}
function showError(m) { $("#error").hidden = !m; $("#error").textContent = m ?? ""; }
function setBusy(on) {
  busy = on;
  document.body.classList.toggle("busy", on);
  for (const b of $$("#render, #variant, #downloads button")) b.disabled = on;
  if (!on) $("#progress").hidden = true;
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

async function render() {
  if (busy) return;
  showError();
  if (innerWidth <= 860) $("#result").scrollIntoView({ behavior: "smooth" });
  const rows = $$("#articles > li"), all = collect(), ed = { ...all, articles: [] }, files = [];
  setBusy(true);
  let timer;
  try {
    for (const [i, a] of all.articles.entries()) {
      if (!a.headline && !a.body) continue; // 何も書いていない欄は飛ばす
      if (!a.headline || !a.body) {
        field(rows[i], a.headline ? "body" : "headline").focus();
        throw new Error(`${i + 1}本目の記事の${a.headline ? "本文" : "見出し"}が空です。書くか、記事を削除してください。`);
      }
      const p = photos.get(rows[i]);
      if (p) {
        a.photo = { path: `photo${i}.jpg`, caption: field(rows[i], "caption").value.trim() };
        files.push([a.photo.path, await jpeg(p.blob)]);
      }
      ed.articles.push(a);
    }
    if (!ed.articles.length) throw new Error("記事を1本以上書いてください。");
    const t0 = Date.now();
    showProgress("紙面を組んでいます", 0, 5);
    timer = setInterval(() => {
      const p = $("#progress p");
      if (!$("#progress progress").hasAttribute("value")) p.textContent = `紙面を組んでいます(${Math.round((Date.now() - t0) / 1000)}秒)。1ページに10〜30秒かかります`;
    }, 1000);
    if (report) showProgress("紙面を組んでいます");
    report = await call("render", { edition: ed, files, option: { paper: $("#size").value, color: $("#color").checked, ads: $("#ads").checked, variant } }, files.map((f) => f[1]));
    showResult();
  } catch (e) {
    showError(e.message);
  } finally {
    clearInterval(timer);
    setBusy(false);
  }
}

function showResult() {
  $$("#pages img").forEach((i) => i.src.startsWith("blob:") && URL.revokeObjectURL(i.src));
  $("#pages").replaceChildren(...report.images.map((d, i) => {
    const url = URL.createObjectURL(new Blob([d], { type: "image/jpeg" }));
    const f = document.createElement("figure"), a = Object.assign(document.createElement("a"), { href: url, target: "_blank" });
    a.append(Object.assign(new Image(), { src: url, alt: `${i + 1}ページ(${report.sections[i]})` }));
    f.append(a, Object.assign(document.createElement("figcaption"), { textContent: `${i + 1}ページ ${report.sections[i]}(押すと大きく表示)` }));
    return f;
  }));
  const tips = [...report.advice, ...report.warnings.filter((w) => !w.includes("見本広告"))];
  $("#advice").hidden = false;
  $("#advice").innerHTML = "<h2></h2><ul></ul>";
  $("#advice h2").textContent = report.ready ? (tips.length ? "このまま使えます。さらに良くするなら" : "分量がそろっています。このまま使えます") : "もう少し書き足すと、新聞らしくなります";
  $("#advice ul").append(...tips.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
  $("#downloads").hidden = $("#variant").hidden = false;
  $("#note").hidden = true;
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
    fill(ed);
    edited();
    $("#open-dialog").close();
    $("#open-error").textContent = "";
  } catch (e) {
    $("#open-error").textContent = e.message;
  } finally {
    $("#open-go").disabled = false;
    $("#progress").hidden = true;
  }
}

// --- 操作 ---
$("#form").addEventListener("submit", (e) => e.preventDefault());
$("#form").addEventListener("input", edited);
$("#articles").addEventListener("change", (e) => {
  if (e.target.type === "file" && e.target.files[0]) {
    const f = e.target.files[0];
    setPhoto(e.target.closest("li"), { name: f.name, blob: f });
    e.target.value = "";
  }
  edited();
});
$("#articles").addEventListener("click", (e) => {
  const act = e.target.dataset.do, li = e.target.closest("li");
  if (act === "up") li.previousElementSibling?.before(li);
  if (act === "down") li.nextElementSibling?.after(li);
  if (act === "unphoto") setPhoto(li);
  if (act === "remove" && ((!size(li) && !field(li, "headline").value) || confirm("この記事を削除しますか?"))) li.remove();
  if (act) edited();
});
const written = () => $$("#articles > li").some((li) => size(li));
const replace = () => !written() || confirm("今の入力を消して入れ替えますか?");
$("#add").onclick = () => { field(addArticle(), "headline").focus(); refresh(); };
$("#blank").onclick = () => replace() && fill({ articles: [{ priority: 1 }, { priority: 2 }, { priority: 3 }, { priority: 4 }, { kind: "column" }] });
$("#sample").onclick = () => replace() && loadSample();
$("#render").onclick = () => { variant = 0; render(); };
$("#variant").onclick = () => { variant++; render(); };
$("#save").onclick = () => download("genkou.md", new Blob([markdown()], { type: "text/markdown" }));
$("#open").onclick = () => $("#open-dialog").showModal();
$("#file").onchange = async (e) => { if (e.target.files[0]) $("#paste").value = await e.target.files[0].text(); };
$("#open-go").onclick = () => $("#paste").value.trim() ? openText($("#paste").value) : ($("#open-error").textContent = "原稿を選ぶか、貼り付けてください。");
$("#ai").onclick = () => $("#ai-dialog").showModal();
$("#to-open").onclick = () => { $("#ai-dialog").close(); $("#open-dialog").showModal(); };
$("#copy").onclick = async () => {
  try { await navigator.clipboard.writeText(prompt()); $("#copied").textContent = "コピーしました。AIに貼り付けてください。"; }
  catch { download("ai-irai.txt", new Blob([prompt()], { type: "text/plain" })); $("#copied").textContent = "コピーできなかったので、ファイルに保存しました。"; }
};
$("#downloads").onclick = async (e) => {
  const kind = e.target.dataset.kind;
  if (!kind || busy) return;
  setBusy(true);
  showError();
  showProgress("書き出しています");
  try {
    for (const f of await call("export", { kind })) download(f.name, new Blob([f.data], { type: f.name.endsWith("pdf") ? "application/pdf" : "image/jpeg" }));
  } catch (e) { showError(e.message); } finally { setBusy(false); }
};
document.addEventListener("click", (e) => $$(".menu[open]").forEach((m) => m.contains(e.target) || (m.open = false)));

let old;
try { old = JSON.parse(localStorage.getItem(KEY)); } catch { /* 壊れていれば見本から始める */ }
old?.articles?.some((a) => a.body) ? fill(old) : await loadSample();
