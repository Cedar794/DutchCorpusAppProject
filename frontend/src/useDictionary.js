import { useEffect, useRef, useState } from "react";

export const modes = {
  lookup: {
    label: "输入荷兰语词或词形",
    placeholder: "输入荷兰语词或词形，如 huizen",
    hint: "输入时联想，回车查询。",
    max: 128,
  },
  semantic: {
    label: "描述你想找的意思",
    placeholder: "描述一个意思，如「可以借书的地方」",
    hint: "用中文、英文或荷兰语描述，回车找词。",
    max: 512,
  },
};
const base = (new URLSearchParams(location.search).get("api") || "").replace(
  /\/+$/,
  "",
);
function cacheSet(cache, key, value, max) {
  cache.delete(key);
  cache.set(key, value);
  if (cache.size > max) cache.delete(cache.keys().next().value);
}
export function entryHash(id, q, mode = "lookup", senseId = null, phrase = null) {
  const params = new URLSearchParams({ q, mode });
  if (senseId) params.set("sense", String(senseId));
  if (phrase) params.set("phrase", phrase);
  return "#/woord/" + id + "?" + params;
}
const queryHash = (mode, q) =>
  "#/" +
  (mode === "semantic" ? "betekenis" : "zoeken") +
  (q ? "?" + new URLSearchParams({ q }) : "");

export function useDictionary() {
  const [mode, setMode] = useState("lookup"),
    [query, setQuery] = useState(""),
    [view, setView] = useState(null);
  const [message, setMessage] = useState(""),
    [error, setError] = useState(false),
    [busy, setBusy] = useState(false);
  const [options, setOptions] = useState([]),
    [selected, setSelected] = useState(-1),
    [wait, setWait] = useState(0);
  const input = useRef(null),
    composing = useRef(false);
  const runtime = useRef({
    mode: "lookup",
    query: "",
    view: null,
    main: null,
    suggest: null,
    timer: null,
    epoch: 0,
    lastSuggest: 0,
    cooldown: 0,
    cache: new Map(),
    views: new Map(),
  });
  const r = runtime.current;
  const notify = (s = "", err = false) => {
    setMessage(s);
    setError(err);
  };
  const updateQuery = (q) => {
    r.query = q;
    setQuery(q);
  };
  const updateMode = (m) => {
    r.mode = m;
    setMode(m);
  };
  const updateView = (v) => {
    r.view = v;
    setView(v);
    document.title = v
      ? (v.kind === "entry" ? v.data.lemma : v.q) + " · Woordhuis"
      : "Woordhuis · 荷兰语词典";
  };
  function closeSuggestions() {
    clearTimeout(r.timer);
    r.epoch++;
    r.suggest?.abort();
    r.suggest = null;
    setOptions([]);
    setSelected(-1);
  }
  function stop() {
    r.main?.abort();
    r.main = null;
    setBusy(false);
  }
  function setCooldown(value) {
    const seconds = Number(value);
    const until =
      value && /^\d+$/.test(value)
        ? Date.now() + seconds * 1000
        : Date.parse(value || "");
    r.cooldown = Math.max(
      r.cooldown,
      Number.isFinite(until) && until > Date.now() ? until : Date.now() + 10000,
    );
    setWait(Math.ceil((r.cooldown - Date.now()) / 1000));
    closeSuggestions();
  }
  async function request(path, { signal, body } = {}) {
    if (Date.now() < r.cooldown) throw Error("查询有些频繁，请稍等片刻再试。");
    const c = new AbortController(),
      forward = () => c.abort();
    if (signal?.aborted) c.abort();
    else signal?.addEventListener("abort", forward, { once: true });
    const timer = setTimeout(() => c.abort(), 35000);
    try {
      const res = await fetch(base + path, {
        signal: c.signal,
        method: body ? "POST" : "GET",
        headers: body ? { "Content-Type": "application/json" } : {},
        body: body ? JSON.stringify(body) : undefined,
        cache: "no-store",
      });
      if (res.status === 429) {
        setCooldown(res.headers.get("Retry-After"));
        throw Error("查询有些频繁，请稍等片刻再试。");
      }
      if (!res.ok)
        throw Error(
          res.status === 404
            ? "暂时没有找到这个词条。"
            : res.status === 422
              ? "输入内容过长或格式不正确，请调整后再试。"
              : "暂时无法完成查询，请稍后再试。",
        );
      return await res.json();
    } catch (e) {
      if (e.name === "AbortError" && !signal?.aborted)
        throw Error("查询时间较长，请稍后再试。");
      if (e instanceof SyntaxError)
        throw Error("暂时无法读取查询结果，请稍后再试。");
      if (e instanceof TypeError)
        throw Error("连接暂时中断，请检查网络后重试。");
      throw e;
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", forward);
    }
  }
  async function action(task) {
    stop();
    closeSuggestions();
    const c = new AbortController();
    r.main = c;
    setBusy(true);
    notify("正在查找…");
    try {
      await task(c.signal);
      if (r.main === c) notify();
    } catch (e) {
      if (!c.signal.aborted && r.main === c) notify(e.message, true);
    } finally {
      if (r.main === c) {
        r.main = null;
        setBusy(false);
      }
    }
  }
  function save(v, hash, replace = false) {
    cacheSet(r.views, hash, v, 12);
    if (location.hash !== hash)
      history[replace ? "replaceState" : "pushState"](null, "", hash);
    updateView(v);
  }
  async function openEntry(
    id,
    q = "",
    kind = r.mode,
    replace = false,
    back = null,
    senseId = null,
    phrase = null,
  ) {
    updateMode(kind);
    updateQuery(q);
    await action(async (signal) => {
      const data = await request(
        `/entries/${id}?sense_limit=${senseId ? 50 : 10}&example_limit=3`,
        { signal },
      );
      if (signal.aborted) return;
      const term = q || data.lemma;
      updateQuery(term);
      const phraseText = phrase || (kind === "lookup" && term.trim());
      const collocation = data.phrases?.find((x) =>
        x.spelling === phraseText && (!senseId || x.sense_id === senseId));
      const selectedId = senseId || collocation?.sense_id || (kind === "lookup" &&
        (data.readings?.find((x) => x.spelling === term.trim())?.sense_id ||
          data.forms?.items?.find((x) => x.form === term.trim())?.sense_id));
      const matched = data.senses.items.find((s) => s.sense_id === selectedId);
      save(
        { kind: "entry", data, q: term, mode: kind, back, matchedId: matched?.sense_id, collocation },
        entryHash(id, term, kind, matched?.sense_id, collocation?.spelling),
        replace,
      );
      window.scrollTo(0, 0);
    });
  }
  async function search() {
    if (r.main) return;
    const q = r.query.trim(),
      kind = r.mode;
    if (!q) {
      notify(
        kind === "lookup" ? "先输入一个荷兰语词。" : "先描述你想找的意思。",
      );
      input.current?.focus();
      return;
    }
    if (q.length > modes[kind].max) {
      notify("输入内容过长，请缩短后再试。", true);
      return;
    }
    await action(async (signal) => {
      const data =
        kind === "lookup"
          ? await request("/lookup?" + new URLSearchParams({ q, limit: "5" }), {
              signal,
            })
          : await request("/semantic-search", {
              signal,
              body: { query: q, limit: 10, include_related: true },
            });
      if (signal.aborted) return;
      if (kind === "lookup" && data.best_match) {
        const matchedId = data.best_match.reading?.sense_id;
        const collocation = data.best_match.match_type === "phrase" ? data.best_match.reading : null;
        const entry = await request(
          `/entries/${data.best_match.lemma_id}?sense_limit=${matchedId ? 50 : 10}&example_limit=3`,
          { signal },
        );
        if (signal.aborted) return;
        save(
          { kind: "entry", data: entry, q, mode: kind, back: null, matchedId, collocation },
          entryHash(entry.lemma_id, q, kind, matchedId, collocation?.spelling),
        );
      } else
        save(
          {
            kind: kind === "lookup" ? "empty" : "semantic",
            data,
            q,
            mode: kind,
          },
          queryHash(kind, q),
        );
    });
  }
  function scheduleSuggestions() {
    closeSuggestions();
    const q = r.query.trim();
    if (
      r.mode !== "lookup" ||
      composing.current ||
      !q ||
      q.length > 128 ||
      Date.now() < r.cooldown
    )
      return;
    const epoch = r.epoch;
    if (r.cache.has(q)) {
      setOptions(r.cache.get(q));
      return;
    }
    r.timer = setTimeout(
      async () => {
        const c = new AbortController();
        r.suggest = c;
        r.lastSuggest = Date.now();
        try {
          const data = await request(
            "/suggest?" + new URLSearchParams({ q, limit: "6" }),
            { signal: c.signal },
          );
          if (
            c.signal.aborted ||
            epoch !== r.epoch ||
            r.mode !== "lookup" ||
            r.query.trim() !== q ||
            document.activeElement !== input.current
          )
            return;
          const items = (data.suggestions || []).slice(0, 6);
          cacheSet(r.cache, q, items, 32);
          setOptions(items);
        } catch (e) {
          if (!c.signal.aborted && epoch === r.epoch) notify(e.message, true);
        } finally {
          if (r.suggest === c) r.suggest = null;
        }
      },
      Math.max(320, 1100 - (Date.now() - r.lastSuggest)),
    );
  }
  function changeQuery(q) {
    stop();
    updateQuery(q);
    notify(
      Date.now() < r.cooldown ? "查询有些频繁，请稍等片刻再试。" : "",
      Date.now() < r.cooldown,
    );
    scheduleSuggestions();
  }
  function changeMode(m) {
    if (m === r.mode) return;
    stop();
    closeSuggestions();
    updateMode(m);
    updateView(null);
    notify();
    history.pushState(null, "", queryHash(m, r.query));
  }
  function choose(item) {
    return openEntry(item.lemma_id, item.reading?.spelling || item.form || item.lemma,
                     "lookup", false, null, item.reading?.sense_id);
  }
  function submit(e) {
    e?.preventDefault();
    if (composing.current) return;
    if (selected >= 0 && options[selected]) return choose(options[selected]);
    return search();
  }
  function keyDown(e) {
    if (composing.current || e.nativeEvent.isComposing || e.keyCode === 229)
      return;
    if (e.key === "Escape" || e.key === "Tab") {
      closeSuggestions();
      return;
    }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && options.length) {
      e.preventDefault();
      setSelected((n) =>
        e.key === "ArrowDown"
          ? (n + 1) % options.length
          : n < 0
            ? options.length - 1
            : (n - 1 + options.length) % options.length,
      );
    }
  }
  async function more(group, senseId) {
    const v = r.view;
    if (!v || v.kind !== "entry" || r.main) return;
    const sense =
        senseId && v.data.senses.items.find((s) => s.sense_id === senseId),
      old = sense ? sense.examples : v.data[group];
    if (!old?.has_more) return;
    const prefix = {
      senses: "sense",
      forms: "form",
      expressions: "expression",
      corpus_examples: "example",
    }[group];
    const path = sense
      ? `/senses/${senseId}/examples?offset=${old.next_offset}&limit=10`
      : `/entries/${v.data.lemma_id}?${prefix}_offset=${old.next_offset}&${prefix}_limit=${group === "forms" ? 50 : 10}`;
    await action(async (signal) => {
      const data = await request(path, { signal });
      if (signal.aborted || r.view !== v) return;
      if (data.edition !== v.data.edition)
        throw Error("词典已更新，请重新查询这个词。");
      const next = sense ? data.examples : data[group],
        merged = { ...next, items: [...old.items, ...next.items] };
      const d = sense
        ? {
            ...v.data,
            senses: {
              ...v.data.senses,
              items: v.data.senses.items.map((s) =>
                s.sense_id === senseId ? { ...s, examples: merged } : s,
              ),
            },
          }
        : { ...v.data, [group]: merged };
      if (data.sources) {
        d.sources = Array.from(new Map(
          [...(v.data.sources || []), ...data.sources].map((s) => [
            s.source_id ?? s.url ?? s.name, s,
          ]),
        ).values());
      }
      save({ ...v, data: d }, location.hash, true);
    });
  }
  function follow(item, e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    openEntry(
      item.lemma_id,
      r.view?.kind === "semantic" ? r.view.q : item.lemma,
      r.mode,
      false,
      r.view?.kind === "semantic" ? location.hash : null,
      item.matched_sense?.sense_id,
      item.matched_phrase?.spelling,
    );
  }
  function route() {
    stop();
    closeSuggestions();
    notify();
    const hash = location.hash || "#/";
    if (r.views.has(hash)) {
      const v = r.views.get(hash);
      updateMode(v.mode);
      updateQuery(v.q);
      updateView(v);
      return;
    }
    const [path, raw = ""] = hash.slice(1).split("?"),
      p = new URLSearchParams(raw),
      id = /^\/woord\/(\d+)$/.exec(path);
    const kind =
      path === "/betekenis" || p.get("mode") === "semantic"
        ? "semantic"
        : "lookup";
    updateMode(kind);
    updateQuery(p.get("q") || "");
    updateView(null);
    if (id) openEntry(id[1], r.query, kind, true, null, Number(p.get("sense")) || null, p.get("phrase"));
    else if (path === "/zoeken" && r.query) search();
  }
  useEffect(() => {
    route();
    window.addEventListener("hashchange", route);
    const tick = setInterval(
      () => setWait(Math.max(0, Math.ceil((r.cooldown - Date.now()) / 1000))),
      1000,
    );
    return () => {
      clearInterval(tick);
      window.removeEventListener("hashchange", route);
      r.main?.abort();
      r.suggest?.abort();
      clearTimeout(r.timer);
    };
  }, []);
  useEffect(() => {
    if (selected >= 0)
      document
        .getElementById("suggestion-" + selected)
        ?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  useEffect(() => {
    if (view?.matchedId)
      document.getElementById("sense-" + view.matchedId)?.scrollIntoView({ block: "center" });
  }, [view?.matchedId]);
  return {
    mode,
    query,
    view,
    message,
    error,
    busy,
    options,
    selected,
    wait,
    input,
    composing,
    changeQuery,
    changeMode,
    choose,
    submit,
    keyDown,
    more,
    follow,
    closeSuggestions,
    scheduleSuggestions,
  };
}
