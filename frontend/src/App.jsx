import { useEffect, useRef } from "react";
import { GlassTabs } from "./components/liquid-glass/glass-tabs";
import { GlassInput } from "./components/liquid-glass/glass-input";
import { GlassButton } from "./components/liquid-glass/glass-button";
import { useDictionary, modes } from "./useDictionary";
import Results, { Icon } from "./Results";
export default function App() {
  const api = useDictionary(),
    wrap = useRef(null),
    spec = modes[api.mode];
  useEffect(() => {
    const close = (e) => {
      if (!wrap.current?.contains(e.target)) api.closeSuggestions();
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, []);
  return (
    <div className={"app-shell " + (api.view ? "has-results" : "")}>
      <div className="ambient" aria-hidden="true">
        <div className="ambient-blue" />
        <div className="ambient-green" />
        <div className="ambient-line" />
      </div>
      <a
        className="skip-link"
        href="#query"
        onClick={(e) => {
          e.preventDefault();
          api.input.current?.focus();
        }}
      >
        跳到查询
      </a>
      <header className="masthead">
        <a className="brand" href="#/" aria-label="Woordhuis 首页">
          <Icon kind="home" />
          <span>
            woordhuis<span className="brand-dot">.</span>
          </span>
        </a>
        <span className="masthead-note">荷兰语词典</span>
      </header>
      <main className="main">
        <section className="search-section" aria-label="词典查询">
          <div className="intro">
            <p className="eyebrow">WOORDEN KRIJGEN BETEKENIS</p>
            <h1>
              找到你想说的词<span>。</span>
            </h1>
          </div>
          <div className="mode-switch">
            <GlassTabs
              size="lg"
              aria-label="查询模式"
              value={api.mode}
              onValueChange={api.changeMode}
              options={[
                { value: "lookup", label: "查词" },
                { value: "semantic", label: "按意思找词" },
              ]}
              highlightClassName="bg-white"
              className="text-slate-800"
            />
          </div>
          <form role="search" onSubmit={api.submit}>
            <label id="query-label" htmlFor="query" className="sr-only">
              {spec.label}
            </label>
            <div ref={wrap} className="search-row">
              <div className="query-wrap">
                <GlassInput
                  ref={api.input}
                  id="query"
                  name="query"
                  size="lg"
                  className="w-full"
                  inputClassName="text-[#213c43] placeholder:text-[#63777c]"
                  clearLabel="清空输入"
                  start={<Icon kind="search" />}
                  value={api.query}
                  onValueChange={api.changeQuery}
                  placeholder={spec.placeholder}
                  maxLength={spec.max}
                  autoComplete="off"
                  spellCheck={false}
                  role="combobox"
                  aria-autocomplete={api.mode === "lookup" ? "list" : "none"}
                  aria-controls="suggestions"
                  aria-expanded={api.options.length > 0}
                  aria-activedescendant={
                    api.selected >= 0 ? "suggestion-" + api.selected : undefined
                  }
                  aria-describedby="search-hint"
                  aria-labelledby="query-label"
                  onKeyDown={api.keyDown}
                  onCompositionStart={() => {
                    api.composing.current = true;
                    api.closeSuggestions();
                  }}
                  onCompositionEnd={() => {
                    api.composing.current = false;
                    api.scheduleSuggestions();
                  }}
                  onFocus={api.scheduleSuggestions}
                  onBlur={() =>
                    setTimeout(() => {
                      if (document.activeElement !== api.input.current)
                        api.closeSuggestions();
                    }, 0)
                  }
                />
                {api.options.length > 0 && (
                  <ul
                    id="suggestions"
                    role="listbox"
                    aria-label="词语联想"
                    className="suggestions"
                  >
                    {api.options.map((item, i) => (
                      <li
                        key={i}
                        id={"suggestion-" + i}
                        role="option"
                        aria-selected={i === api.selected}
                        onPointerDown={(e) => e.preventDefault()}
                        onClick={() => api.choose(item)}
                      >
                        <Icon kind="search" />
                        <span lang="nl">{item.reading?.spelling || item.lemma}</span>
                        {item.match_type === "phrase" && <small>搭配 · <span lang="nl">{item.lemma}</span></small>}
                        {!item.reading && item.form && item.form !== item.lemma && (
                          <small lang="nl">{item.form}</small>
                        )}
                        <Icon />
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <GlassButton
                id="search-button"
                type="submit"
                size="lg"
                material="tinted"
                className="bg-[#245b66] text-white shrink-0"
                disabled={api.busy || api.wait > 0}
                aria-label={
                  api.wait > 0 ? `请等待 ${api.wait} 秒后查询` : "查询"
                }
                icon={<Icon />}
              >
                {api.wait > 0 ? `${api.wait} 秒` : api.busy ? "查找中" : "查询"}
              </GlassButton>
            </div>
            <p id="search-hint" className="search-hint">
              {spec.hint}
            </p>
          </form>
        </section>
        {api.message && (
          <p
            role="status"
            aria-live="polite"
            className={"status " + (api.error ? "error" : "")}
          >
            {api.busy && <span className="loading-dot" aria-hidden="true" />}
            {api.message}
          </p>
        )}
        <p className="sr-only" aria-live="polite">
          {api.view
            ? api.view.kind === "entry"
              ? `已显示 ${api.view.data.lemma} 的词条详情。`
              : "已显示查询结果。"
            : ""}
        </p>
        <Results api={api} />
      </main>
      <footer className="footer">
        <p>
          Woordhuis <span>·</span> 让意思有处可寻
        </p>
        <a
          href="https://beian.miit.gov.cn/"
          target="_blank"
          rel="noopener noreferrer"
        >
          沪ICP备2026002857号-2
        </a>
      </footer>
    </div>
  );
}
