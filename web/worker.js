// 組版は重いので、画面とは別の作業場(Web Worker)で動かす。
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const say = (step, total, text) => postMessage({ type: "progress", step, total, text });
let ready;

async function load() {
  const total = 5;
  say(0, total, "Pythonを読み込んでいます");
  const [{ loadPyodide }, info] = await Promise.all([
    import(PYODIDE + "pyodide.mjs"), fetch("info.json").then((r) => r.json())]);
  const py = await loadPyodide({ indexURL: PYODIDE });
  say(1, total, "部品を読み込んでいます");
  await py.loadPackage(["micropip", "pillow", "pydantic"]);
  say(2, total, "組版ツールを読み込んでいます");
  const mip = py.pyimport("micropip");
  await mip.install(["uharfbuzz==0.57.0", "pypdfium2==5.16.1"]);
  await mip.install.callKwargs(new URL(info.wheel, location.href).href, { deps: false });
  say(3, total, "書体を読み込んでいます");
  py.FS.mkdirTree("/fonts");
  await Promise.all(info.fonts.map(async (f) => {
    const r = await fetch("fonts/" + f);
    if (!r.ok) throw new Error("書体を読み込めませんでした");
    py.FS.writeFile("/fonts/" + f.replace(".otf", ".ttc"), new Uint8Array(await r.arrayBuffer()));
  }));
  say(4, total, "仕上げています");
  py.runPython('import os\nos.environ["SHINBUN_FONTS"] = "/fonts"');
  const ns = py.globals.get("dict")();
  py.runPython(await fetch("bridge.py").then((r) => r.text()), { globals: ns });
  say(5, total, "準備ができました");
  return { py, call: (name, ...a) => JSON.parse(ns.get(name)(...a)) };
}

const work = {
  photo: ({ py }, { name, data }) => py.FS.writeFile("/work/" + name, new Uint8Array(data)),
  start: () => true,
  render({ py, call }, { edition, option }) {
    const rep = call("render", JSON.stringify(edition), JSON.stringify(option));
    if (rep.images) rep.images = rep.images.map((p) => py.FS.readFile(p));
    return rep;
  },
  export: ({ py, call }, { kind }) => call("export", kind).map((p) => ({ name: p.split("/").pop(), data: py.FS.readFile(p) })),
  parse: ({ call }, { text }) => call("parse", text),
};

onmessage = async ({ data: { id, op, args } }) => {
  try {
    ready ??= load().catch((e) => { ready = null; throw e; });
    postMessage({ id, result: await work[op](await ready, args) });
  } catch (e) {
    // Pythonのエラーは最後の行だけが利用者向けの説明になっている
    const line = String(e.message ?? e).trim().split("\n").pop().replace(/^[\w.]*(Error|Exception): /, "");
    postMessage({ id, error: line });
  }
};
